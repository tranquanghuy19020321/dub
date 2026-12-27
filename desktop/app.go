package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"syscall"
	"time"
	"unsafe"

	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/runtime"
	"golang.org/x/sys/windows"
)

// App mở backend Python chạy ngầm rồi chuyển cửa sổ sang giao diện của nó.
// Chuyển hẳn trang thay vì proxy qua Wails để video tua được và không bị nạp hết vào RAM.
type App struct {
	ctx  context.Context
	once sync.Once
	mu   sync.Mutex
	cmd  *exec.Cmd // nil nếu dùng backend đang chạy sẵn (start.bat)
}

var client = &http.Client{Timeout: 3 * time.Second}

func env(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func addr() string { return "127.0.0.1:" + env("DUB_STUDIO_PORT", "8765") }

type job struct {
	Status string `json:"status"`
}

func getJobs() (jobs []job, err error) {
	r, err := client.Get("http://" + addr() + "/api/jobs")
	if err != nil {
		return nil, err
	}
	defer r.Body.Close()
	if r.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("HTTP %d", r.StatusCode)
	}
	err = json.NewDecoder(r.Body).Decode(&jobs)
	return
}

func (a *App) startup(ctx context.Context) {
	a.ctx = ctx
	if err := killChildrenOnExit(); err != nil {
		runtime.LogError(ctx, "job object: "+err.Error())
	}
}

// domReady được gọi lại sau mỗi lần chuyển trang, chỉ chạy lần đầu.
func (a *App) domReady(context.Context) {
	a.once.Do(func() {
		go func() {
			js := fmt.Sprintf("location.replace(%q)", "http://"+addr()+"/")
			if err := a.startBackend(); err != nil {
				msg, _ := json.Marshal(err.Error())
				js = "fail(" + string(msg) + ")"
			}
			runtime.WindowExecJS(a.ctx, js)
		}()
	})
}

func (a *App) startBackend() error {
	// Phải kiểm tra trước: hai backend dùng chung database sẽ phá hàng đợi của nhau.
	if c, err := net.DialTimeout("tcp", addr(), time.Second); err == nil {
		c.Close()
		if _, err := getJobs(); err == nil {
			return nil
		}
		return fmt.Errorf("Cổng %s đang bị chương trình khác dùng, hoặc Dub Studio cũ bị treo. Tắt nó rồi mở lại.", addr())
	}

	root, err := findRoot()
	if err != nil {
		return err
	}
	py := filepath.Join(root, ".venv", "Scripts", "python.exe")
	if _, err := os.Stat(filepath.Join(root, ".venv", "ready")); err != nil {
		return errors.New("Chưa cài thư viện Python. Chạy start.bat một lần cho nó tự cài, tắt đi rồi mở lại app.")
	}
	data := env("DUB_STUDIO_DATA", filepath.Join(root, "data"))
	if err := os.MkdirAll(data, 0o755); err != nil {
		return err
	}
	logPath := filepath.Join(data, "app.log")
	logFile, err := os.Create(logPath)
	if err != nil {
		return err
	}
	defer logFile.Close()

	cmd := exec.Command(py, "-u", "-m", "app.main")
	cmd.Dir = root
	cmd.Env = append(os.Environ(), "DUB_STUDIO_NO_BROWSER=1", "PYTHONIOENCODING=utf-8")
	cmd.Stdout, cmd.Stderr = logFile, logFile
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: windows.CREATE_NO_WINDOW}
	if err := cmd.Start(); err != nil {
		return err
	}
	a.mu.Lock()
	a.cmd = cmd
	a.mu.Unlock()

	exited := make(chan struct{})
	go func() { cmd.Wait(); close(exited) }()
	timeout := time.After(2 * time.Minute)
	for {
		if _, err := getJobs(); err == nil {
			return nil
		}
		select {
		case <-exited:
			return fmt.Errorf("Backend không chạy được. Log: %s\n\n%s", logPath, tail(logPath))
		case <-timeout:
			return fmt.Errorf("Backend khởi động quá lâu. Log: %s\n\n%s", logPath, tail(logPath))
		case <-time.After(300 * time.Millisecond):
		}
	}
}

func (a *App) beforeClose(ctx context.Context) (prevent bool) {
	a.mu.Lock()
	own := a.cmd != nil
	a.mu.Unlock()
	if !own {
		return false
	}
	jobs, _ := getJobs()
	n := 0
	for _, j := range jobs {
		if j.Status == "running" {
			n++
		}
	}
	if n == 0 {
		return false
	}
	ans, err := runtime.MessageDialog(ctx, runtime.MessageDialogOptions{
		Type:          runtime.QuestionDialog,
		Title:         "Dub Studio",
		Message:       fmt.Sprintf("Đang chạy dở %d việc. Tắt app sẽ dừng hết. Vẫn tắt?", n),
		DefaultButton: "No",
	})
	return err == nil && ans != "Yes"
}

func (a *App) shutdown(context.Context) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.cmd != nil {
		// Tắt cả cây tiến trình: python trong .venv chỉ là launcher của python thật.
		k := exec.Command("taskkill", "/T", "/F", "/PID", fmt.Sprint(a.cmd.Process.Pid))
		k.SysProcAttr = &syscall.SysProcAttr{CreationFlags: windows.CREATE_NO_WINDOW}
		k.Run()
	}
}

func (a *App) secondInstance(options.SecondInstanceData) {
	runtime.WindowUnminimise(a.ctx)
	runtime.Show(a.ctx)
}

// findRoot đi ngược từ thư mục chứa exe lên tới thư mục có app/main.py.
func findRoot() (string, error) {
	exe, err := os.Executable()
	if err != nil {
		return "", err
	}
	for d := filepath.Dir(exe); ; d = filepath.Dir(d) {
		if _, err := os.Stat(filepath.Join(d, "app", "main.py")); err == nil {
			return d, nil
		}
		if d == filepath.Dir(d) {
			return "", errors.New("Không thấy thư mục Dub Studio. Để DubStudio.exe trong thư mục dự án, muốn mở từ Desktop thì tạo shortcut.")
		}
	}
}

func tail(path string) string {
	b, _ := os.ReadFile(path)
	if len(b) > 2000 {
		b = b[len(b)-2000:]
	}
	return string(b)
}

// killChildrenOnExit gắn app vào một job object: app có bị crash hay End task
// thì Windows cũng dọn luôn python và ffmpeg.
func killChildrenOnExit() error {
	h, err := windows.CreateJobObject(nil, nil)
	if err != nil {
		return err
	}
	info := windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION{}
	info.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	if _, err := windows.SetInformationJobObject(h, windows.JobObjectExtendedLimitInformation,
		uintptr(unsafe.Pointer(&info)), uint32(unsafe.Sizeof(info))); err != nil {
		return err
	}
	return windows.AssignProcessToJobObject(h, windows.CurrentProcess())
}
