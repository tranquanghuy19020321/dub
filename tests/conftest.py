import os
import tempfile

os.environ["DUB_STUDIO_DATA"] = tempfile.mkdtemp(prefix="dubtest")
