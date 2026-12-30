package main

// #cgo pkg-config: gtk+-3.0
// #include <gtk/gtk.h>
import "C"
import (
	"log"
	"os"
	"os/exec"
	"path/filepath"

	webview "github.com/webview/webview_go"
)

type WebView = webview.WebView

func backend(dir string) *exec.Cmd {
	python := os.Getenv("CODEX_RELAY_PYTHON")
	if python == "" {
		python = filepath.Join(dir, "runtime", "bin", "python3.14")
	}
	cmd := exec.Command(python, "-B", "-X", "utf8", "-m", "codex_relay.windows_bridge")
	cmd.Dir = dir
	return cmd
}

func newWindow() WebView {
	if C.gtk_init_check(nil, nil) == 0 {
		log.Fatal("Codex Relay requires a graphical session (Wayland or X11)")
	}
	w := webview.New(false)
	w.SetTitle("Codex Relay")
	w.SetSize(1180, 800, webview.HintNone)
	w.SetSize(840, 580, webview.HintMin)
	return w
}

func installTray(WebView, string) func() { return func() {} }
