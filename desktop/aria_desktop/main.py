"""ARIA local desktop chat.

This first usable client talks only to an Ollama server on this computer.
Conversation turns stay in memory and are discarded when the window closes.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import tkinter as tk
from tkinter import ttk, messagebox


APP_TITLE = "ARIA"
DEFAULT_ENDPOINT = os.environ.get("ARIA_OLLAMA_URL", "http://127.0.0.1:11434")
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_PROMPT_CHARS = 20_000
REQUEST_TIMEOUT = 180


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirects are disabled", headers, fp)


def validate_endpoint(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Yerel Ollama adresi gerekli.")
    parsed = urlsplit(value.strip())
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Adres veya port numarası geçersiz.") from exc
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "http"
        or host not in {"localhost", "127.0.0.1", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or (port is not None and not 1 <= port <= 65535)
    ):
        raise ValueError("Güvenlik için yalnızca bu bilgisayardaki Ollama adresi kullanılabilir.")
    authority = f"[{host}]" if ":" in host else host
    return f"http://{authority}:{port or 11434}"


class OllamaClient:
    def __init__(self, endpoint: str):
        self.endpoint = validate_endpoint(endpoint)
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect()
        )

    def _request(self, path: str, payload: dict | None = None) -> dict:
        data = None if payload is None else json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="GET" if data is None else "POST",
        )
        try:
            with self.opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RuntimeError("Model yanıtı izin verilen boyutu aştı.")
            result = json.loads(raw.decode("utf-8"))
            if not isinstance(result, dict):
                raise RuntimeError("Ollama geçersiz bir yanıt gönderdi.")
            return result
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise RuntimeError("Ollama bulunamadı. Ollama'nın açık olduğundan emin ol.") from exc
            raise RuntimeError(f"Ollama HTTP hatası: {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError,
                json.JSONDecodeError) as exc:
            raise RuntimeError("Ollama'ya bağlanılamadı. Ollama'nın bu bilgisayarda çalıştığını kontrol et.") from exc

    def list_models(self) -> list[str]:
        data = self._request("/api/tags")
        models = data.get("models")
        if not isinstance(models, list):
            raise RuntimeError("Ollama model listesi okunamadı.")
        names = []
        for item in models:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                names.append(item["name"])
        return sorted(set(names))

    def chat(self, model: str, messages: list[dict]) -> str:
        if not model or len(model) > 200:
            raise ValueError("Önce geçerli bir model seç.")
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        data = self._request("/api/chat", payload)
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise RuntimeError("Modelden okunabilir bir yanıt alınamadı.")
        return message["content"].strip()


class AriaDesktop:
    BG = "#101827"
    PANEL = "#172438"
    PANEL_2 = "#203149"
    TEXT = "#edf3fb"
    MUTED = "#9aabc1"
    ACCENT = "#4d9de0"
    USER = "#8fc8ff"
    ARIA = "#a9e5c2"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("ARIA | Yerel Asistan")
        self.root.geometry("940x720")
        self.root.minsize(700, 520)
        self.root.configure(bg=self.BG)
        self.events: queue.Queue = queue.Queue()
        self.messages: list[dict] = []
        self.client: OllamaClient | None = None
        self.busy = False

        self._build_ui()
        self._set_status("Ollama bağlantısı kontrol ediliyor…")
        self.root.after(100, self._poll_events)
        self._load_models()

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=self.PANEL_2,
                        background=self.PANEL_2, foreground=self.TEXT,
                        arrowcolor=self.TEXT)
        style.configure("TButton", padding=(12, 8), font=("Segoe UI", 10))
        style.configure("Accent.TButton", background=self.ACCENT,
                        foreground="#ffffff", borderwidth=0)
        style.map("Accent.TButton", background=[("disabled", "#52657b"), ("active", "#3888cc")])

        header = tk.Frame(self.root, bg=self.PANEL, padx=22, pady=16)
        header.pack(fill="x")
        tk.Label(header, text="ARIA", bg=self.PANEL, fg=self.TEXT,
                 font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(header, text="YEREL ASİSTAN", bg=self.PANEL, fg=self.MUTED,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(12, 0), pady=(8, 0))
        self.status = tk.Label(header, text="", bg=self.PANEL, fg=self.MUTED,
                               font=("Segoe UI", 9))
        self.status.pack(side="right", pady=(8, 0))

        toolbar = tk.Frame(self.root, bg=self.BG, padx=18, pady=12)
        toolbar.pack(fill="x")
        tk.Label(toolbar, text="MODEL", bg=self.BG, fg=self.MUTED,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        self.model_var = tk.StringVar()
        self.model_box = ttk.Combobox(toolbar, textvariable=self.model_var,
                                      state="readonly", width=32)
        self.model_box.pack(side="left", padx=(10, 8))
        ttk.Button(toolbar, text="Modelleri yenile",
                   command=self._load_models).pack(side="left")
        ttk.Button(toolbar, text="Sohbeti temizle",
                   command=self._clear_chat).pack(side="right")

        chat_frame = tk.Frame(self.root, bg=self.PANEL, padx=14, pady=14)
        chat_frame.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        self.chat_view = tk.Text(
            chat_frame, wrap="word", state="disabled", bg=self.PANEL,
            fg=self.TEXT, insertbackground=self.TEXT, relief="flat",
            padx=14, pady=12, font=("Segoe UI", 11), spacing1=4, spacing3=8,
        )
        scrollbar = ttk.Scrollbar(chat_frame, command=self.chat_view.yview)
        self.chat_view.configure(yscrollcommand=scrollbar.set)
        self.chat_view.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.chat_view.tag_configure("welcome", foreground=self.MUTED,
                                     font=("Segoe UI", 10), spacing3=12)
        self.chat_view.tag_configure("user_label", foreground=self.USER,
                                     font=("Segoe UI", 10, "bold"))
        self.chat_view.tag_configure("aria_label", foreground=self.ARIA,
                                     font=("Segoe UI", 10, "bold"))
        self.chat_view.tag_configure("body", foreground=self.TEXT,
                                     font=("Segoe UI", 11), lmargin1=4, lmargin2=4,
                                     spacing3=12)
        self._append("welcome", "ARIA hazır olduğunda burada konuşmaya başlayabilirsin.\n"
                                "Bu ilk sürüm yanıtları bilgisayarındaki Ollama modelinden alır. "
                                "Sohbet geçmişi dosyaya kaydedilmez.")

        composer = tk.Frame(self.root, bg=self.BG, padx=18, pady=(0, 8))
        composer.pack(fill="x")
        self.input = tk.Text(composer, height=3, wrap="word", bg=self.PANEL_2,
                             fg=self.TEXT, insertbackground=self.TEXT,
                             relief="flat", padx=12, pady=10,
                             font=("Segoe UI", 11))
        self.input.pack(side="left", fill="x", expand=True)
        self.input.bind("<Return>", self._enter_send)
        self.input.bind("<Shift-Return>", lambda _e: None)
        self.send_button = ttk.Button(composer, text="Gönder",
                                      style="Accent.TButton", command=self._send)
        self.send_button.pack(side="left", padx=(10, 0), fill="y")
        tk.Label(self.root, text="Enter: gönder  •  Shift+Enter: yeni satır  •  Sohbet yalnızca bu oturumda tutulur",
                 bg=self.BG, fg=self.MUTED, font=("Segoe UI", 8)).pack(pady=(0, 10))

    def _append(self, tag: str, text: str):
        self.chat_view.configure(state="normal")
        self.chat_view.insert("end", text + "\n", tag)
        self.chat_view.see("end")
        self.chat_view.configure(state="disabled")

    def _set_status(self, text: str):
        self.status.configure(text=text)

    def _load_models(self):
        if self.busy:
            return
        self._set_status("Modeller yükleniyor…")
        self.send_button.configure(state="disabled")

        def worker():
            try:
                client = OllamaClient(DEFAULT_ENDPOINT)
                models = client.list_models()
                self.events.put(("models", client, models, None))
            except Exception as exc:
                self.events.put(("models", None, [], str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def _poll_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "models":
                    _, client, models, error = event
                    if error:
                        self.client = None
                        self.model_box["values"] = []
                        self.model_var.set("")
                        self._set_status("Bağlantı yok")
                        self._append("welcome", error + "\nAdres: " + DEFAULT_ENDPOINT)
                    else:
                        self.client = client
                        self.model_box["values"] = models
                        if models:
                            if self.model_var.get() not in models:
                                self.model_var.set(models[0])
                            self._set_status(f"Bağlandı • {len(models)} model")
                        else:
                            self.model_var.set("")
                            self._set_status("Model bulunamadı")
                            self._append("welcome", "Ollama çalışıyor ancak yüklü model bulunamadı. "
                                                      "Ollama'ya bir sohbet modeli kurduktan sonra modelleri yenile.")
                    self.send_button.configure(state="normal")
                elif kind == "reply":
                    _, answer, error, user_text = event
                    self.busy = False
                    self.send_button.configure(state="normal")
                    if error:
                        self._append("welcome", "Yanıt alınamadı: " + error)
                        if self.messages and self.messages[-1].get("role") == "user":
                            self.messages.pop()
                    else:
                        self.messages.append({"role": "assistant", "content": answer})
                        self._append("aria_label", "ARIA")
                        self._append("body", answer or "(Boş yanıt)")
                    self._set_status("Hazır")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def _enter_send(self, event):
        if event.state & 0x0001:
            return None
        self._send()
        return "break"

    def _send(self):
        text = self.input.get("1.0", "end").strip()
        if not text or self.busy:
            return
        if self.client is None:
            self._append("welcome", "Önce Ollama bağlantısını kurmalısın. Ollama'yı açıp modelleri yenile.")
            return
        model = self.model_var.get()
        if not model:
            self._append("welcome", "Önce listeden bir model seç.")
            return
        if len(text) > MAX_PROMPT_CHARS:
            messagebox.showwarning("Mesaj çok uzun", f"Mesaj en fazla {MAX_PROMPT_CHARS:,} karakter olabilir.")
            return

        self.input.delete("1.0", "end")
        self._append("user_label", "SEN")
        self._append("body", text)
        self.messages.append({"role": "user", "content": text})
        self.busy = True
        self.send_button.configure(state="disabled")
        self._set_status("ARIA düşünüyor…")
        history = list(self.messages)
        client = self.client

        def worker():
            try:
                answer = client.chat(model, history)
                self.events.put(("reply", answer, None, text))
            except Exception as exc:
                self.events.put(("reply", None, str(exc), text))
        threading.Thread(target=worker, daemon=True).start()

    def _clear_chat(self):
        self.messages.clear()
        self.chat_view.configure(state="normal")
        self.chat_view.delete("1.0", "end")
        self.chat_view.configure(state="disabled")
        self._append("welcome", "Sohbet temizlendi. Yeni bir konuşma başlatabilirsin.")

def main():
    root = tk.Tk()
    AriaDesktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
