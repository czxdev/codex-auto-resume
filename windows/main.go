package main

import (
	"bytes"
	"crypto/rand"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

//go:embed ui/index.html
var html string

//go:embed ui/style.css
var css string

//go:embed ui/app.js
var js string

//go:embed ui/smoke.js
var smoke string

func request(dir string, data json.RawMessage) []byte {
	cmd := backend(dir)
	cmd.Stdin = bytes.NewReader(data)
	out, err := cmd.Output()
	if err == nil && json.Valid(out) {
		var escaped bytes.Buffer
		json.HTMLEscape(&escaped, out)
		return escaped.Bytes()
	}
	msg := "Invalid backend response"
	if err != nil {
		msg = err.Error()
		if e, ok := err.(*exec.ExitError); ok {
			msg += " " + string(e.Stderr)
		}
	}
	out, _ = json.Marshal(map[string]string{"error": msg})
	return out
}

func platformLabel() string {
	arch := runtime.GOARCH
	if arch == "amd64" {
		arch = "x64"
	}
	return strings.ToUpper(runtime.GOOS[:1]) + runtime.GOOS[1:] + " " + arch
}

func main() {
	runtime.LockOSThread()
	exe, err := os.Executable()
	if err != nil {
		panic(err)
	}
	dir := filepath.Dir(exe)
	if len(os.Args) > 1 && os.Args[1] == "--self-test" {
		for _, op := range []string{"boot", "sessions", "guard-progress"} {
			out := request(dir, []byte(`{"op":"`+op+`"}`))
			var r map[string]json.RawMessage
			if json.Unmarshal(out, &r) != nil || r["value"] == nil {
				os.Exit(1)
			}
		}
		return
	}
	w := newWindow()
	defer w.Destroy()

	b := make([]byte, 32)
	if _, err = rand.Read(b); err != nil {
		panic(err)
	}
	token := hex.EncodeToString(b)
	cleanup := installTray(w, token)
	defer cleanup()
	err = w.Bind("relayNative", func(key string, id int, data json.RawMessage) error {
		if key != token {
			return errors.New("Invalid window")
		}
		go func() {
			result := request(dir, data)
			script, _ := json.Marshal([]any{id, json.RawMessage(result)})
			w.Dispatch(func() {
				w.Eval("window.receiveRelay?.(..." + string(script) + ")")
			})
		}()
		return nil
	})
	if err != nil {
		panic(err)
	}
	testing := len(os.Args) > 1 && os.Args[1] == "--ui-test" && os.Getenv("CODEX_RELAY_TEST_MODE") == "1"
	if testing {
		time.AfterFunc(90*time.Second, func() { os.Exit(2) })
		err = w.Bind("smokeResult", func(result string) error {
			if result != "ok" {
				os.WriteFile(filepath.Join(dir, "ui-failure.txt"), []byte(result), 0600)
				os.Exit(3)
			}
			os.Exit(0)
			return nil
		})
		if err != nil {
			panic(err)
		}
		js += "\n" + smoke
	}
	script := strings.NewReplacer("__WINDOW_KEY__", token, "__PLATFORM__", platformLabel()).Replace(js)
	w.SetHtml(strings.NewReplacer("/*CSS*/", css, "/*JS*/", script).Replace(html))
	w.Run()
	if testing {
		os.Exit(4)
	}
}
