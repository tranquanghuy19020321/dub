package main

import (
	"embed"
	"log"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/options/windows"
)

//go:embed all:frontend/dist
var assets embed.FS

func main() {
	a := &App{}
	err := wails.Run(&options.App{
		Title:                    "Dub Studio",
		Width:                    1280,
		Height:                   820,
		MinWidth:                 800,
		MinHeight:                560,
		BackgroundColour:         options.NewRGB(13, 13, 26),
		EnableDefaultContextMenu: true, // chuột phải để copy/dán
		AssetServer:              &assetserver.Options{Assets: assets},
		OnStartup:                a.startup,
		OnDomReady:               a.domReady,
		OnBeforeClose:            a.beforeClose,
		OnShutdown:               a.shutdown,
		// Thanh tiêu đề cùng màu với web/style.css (--side, --text, --dim, --line). Đổi màu cần Windows 11.
		Windows: &windows.Options{
			Theme: windows.Dark,
			CustomTheme: &windows.ThemeSettings{
				DarkModeTitleBar:          windows.RGB(15, 15, 31),
				DarkModeTitleBarInactive:  windows.RGB(15, 15, 31),
				DarkModeTitleText:         windows.RGB(241, 241, 248),
				DarkModeTitleTextInactive: windows.RGB(162, 162, 187),
				DarkModeBorder:            windows.RGB(46, 46, 72),
				DarkModeBorderInactive:    windows.RGB(46, 46, 72),
			},
		},
		SingleInstanceLock: &options.SingleInstanceLock{
			UniqueId:               "dub-studio-desktop",
			OnSecondInstanceLaunch: a.secondInstance,
		},
	})
	if err != nil {
		log.Fatal(err)
	}
}
