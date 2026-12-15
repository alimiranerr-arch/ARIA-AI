"""ARIA Desktop UI shell. Server calls stay disabled until a real API endpoint is configured."""
from __future__ import annotations
import os, sys
from pathlib import Path
from PySide6.QtCore import Qt, QStandardPaths
from aria_desktop.message_rendering import append_plain_message
from aria_desktop.learning_worker import LearningWorker
from aria_desktop.video_learning_page import VideoLearningPage
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QPushButton, QStackedWidget, QTextEdit, QVBoxLayout, QWidget
APP_NAME, VERSION = "ARIA", "0.2.0"
SUPPORTED_FILES = "Documents and images (*.pdf *.png *.jpg *.jpeg *.webp *.txt)"

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.api_url = os.getenv("ARIA_API_BASE_URL", "").strip().rstrip("/")
        self.setWindowTitle(f"{APP_NAME} · {VERSION}")
        self.resize(1280, 820); self.setMinimumSize(960, 640)
        self.setStyleSheet("""
        * { font-family:'Segoe UI'; }
        QMainWindow,QWidget { background:#0b1020;color:#edf1ff;font-size:14px; }
        QFrame#Sidebar { background:#0e1528;border-right:1px solid #202b45; }
        QLabel#Logo { color:#aab8ff;font-size:30px;font-weight:800;letter-spacing:2px; }
        QLabel#Eyebrow { color:#8290b4;font-size:10px;font-weight:700;letter-spacing:2px; }
        QLabel#Muted { color:#8d9ab8; }
        QLabel#PageTitle { font-size:27px;font-weight:750;color:#f5f7ff; }
        QLabel#HeroTitle { font-size:25px;font-weight:750;color:#f4f6ff; }
        QLabel#HeroText { color:#aab6d2;font-size:14px; }
        QFrame#Card { background:#121c33;border:1px solid #263452;border-radius:18px; }
        QFrame#Hero { background:#172448;border:1px solid #344a83;border-radius:22px; }
        QPushButton { background:transparent;color:#aebbd7;border:1px solid transparent;border-radius:10px;padding:12px 14px;text-align:left; }
        QPushButton:hover { background:#1b2946;color:white; }
        QPushButton#NavActive { background:#202f55;color:white;border:1px solid #354b7b; }
        QPushButton#Primary { background:#788cff;color:#081126;border:0;border-radius:11px;padding:13px 20px;font-weight:750;text-align:center; }
        QPushButton#Primary:hover { background:#9aa8ff; }
        QLineEdit,QTextEdit,QListWidget { background:#0e172b;border:1px solid #2b3a5b;border-radius:12px;padding:12px;selection-background-color:#536bd5; }
        QLineEdit:focus,QTextEdit:focus { border:1px solid #8295ff; }
        """)
        root=QWidget(); outer=QHBoxLayout(root); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        sidebar=QFrame(); sidebar.setObjectName("Sidebar"); sidebar.setFixedWidth(244)
        side=QVBoxLayout(sidebar); side.setContentsMargins(20,26,20,22); side.setSpacing(9)
        side.addWidget(QLabel("ARIA",objectName="Logo")); side.addWidget(QLabel("PERSONAL AI WORKSPACE",objectName="Eyebrow")); side.addSpacing(28)
        self.nav_buttons=[]
        for label,index in (("◈   Sohbet",0),("▧   Dosyalar",1),("▣   Öğrenme",2),("▶   Video öğrenimi",3),("⚙   Ayarlar",4)):
            b=QPushButton(label); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda checked=False,i=index:self.navigate(i)); side.addWidget(b); self.nav_buttons.append(b)
        side.addStretch()
        side.addWidget(QLabel("●  Sunucu yapılandırılmadı" if not self.api_url else "●  Sunucu adresi tanımlı",objectName="Muted"))
        side.addWidget(QLabel(f"ARIA DESKTOP  {VERSION}",objectName="Eyebrow"))
        content=QWidget(); cl=QVBoxLayout(content); cl.setContentsMargins(34,26,34,28); cl.setSpacing(18)
        top=QHBoxLayout(); top.addWidget(QLabel("ÇALIŞMA ALANI",objectName="Eyebrow")); top.addStretch(); top.addWidget(QLabel("Windows  ·  Türkçe",objectName="Muted")); cl.addLayout(top)
        self.pages=QStackedWidget(); self.pages.addWidget(self._chat_page()); self.pages.addWidget(self._files_page()); self.pages.addWidget(self._learning_page()); self.pages.addWidget(VideoLearningPage()); self.pages.addWidget(self._settings_page()); cl.addWidget(self.pages,1)
        self.learning_worker=None
        outer.addWidget(sidebar); outer.addWidget(content,1); self.setCentralWidget(root); self.navigate(0)
    def navigate(self,index):
        self.pages.setCurrentIndex(index)
        for i,b in enumerate(self.nav_buttons):
            b.setObjectName("NavActive" if i==index else ""); b.style().unpolish(b); b.style().polish(b)
    def _heading(self,title,subtitle):
        box=QVBoxLayout(); box.setSpacing(5); box.addWidget(QLabel(title,objectName="PageTitle")); box.addWidget(QLabel(subtitle,objectName="Muted")); return box
    def _chat_page(self):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,4,0,0); layout.setSpacing(18)
        layout.addLayout(self._heading("Sohbet","Fikirlerini konuş, projelerini düzenle ve birlikte üret."))
        hero=QFrame(); hero.setObjectName("Hero"); h=QVBoxLayout(hero); h.setContentsMargins(26,24,26,24); h.setSpacing(9)
        h.addWidget(QLabel("MERHABA, BEN ARIA",objectName="Eyebrow")); h.addWidget(QLabel("Birlikte büyük işler yapalım.",objectName="HeroTitle"))
        h.addWidget(QLabel("Masaüstü deneyimi yenilendi. Gerçek yapay zekâ hizmetleri, seçilecek ARIA sunucusuna bağlandıktan sonra etkinleşecek.",objectName="HeroText")); layout.addWidget(hero)
        self.messages=QTextEdit(); self.messages.setReadOnly(True); self.messages.setAcceptRichText(False); self.messages.setPlaceholderText("Sohbet geçmişin burada görüntülenecek…"); layout.addWidget(self.messages,1)
        row=QHBoxLayout(); attach=QPushButton("＋  Dosya"); attach.clicked.connect(self._choose_file); self.prompt=QLineEdit(); self.prompt.setPlaceholderText("ARIA'ya mesaj yaz…"); self.prompt.returnPressed.connect(self._send_message)
        send=QPushButton("Gönder  ➜"); send.setObjectName("Primary"); send.clicked.connect(self._send_message); row.addWidget(attach); row.addWidget(self.prompt,1); row.addWidget(send); layout.addLayout(row); return page
    def _files_page(self):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,4,0,0); layout.addLayout(self._heading("Dosya merkezi","Dosyalarını seç ve sunucu bağlantısı hazır olduğunda analiz akışına ekle."))
        card=QFrame(); card.setObjectName("Card"); inner=QVBoxLayout(card); inner.setContentsMargins(22,20,22,20); inner.addWidget(QLabel("Seçilen dosyalar")); self.file_list=QListWidget(); inner.addWidget(self.file_list)
        choose=QPushButton("＋  Dosya seç"); choose.setObjectName("Primary"); choose.clicked.connect(self._choose_file); inner.addWidget(choose); layout.addWidget(card,1); return page
    def _learning_page(self):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,4,0,0); layout.setSpacing(16)
        layout.addLayout(self._heading("Programlama öğrenimi","ARIA'nın yerel model üzerinden ders çalışmasını ve bilgisini sınamasını başlat."))
        card=QFrame(); card.setObjectName("Card"); box=QVBoxLayout(card); box.setContentsMargins(22,20,22,20); box.setSpacing(12)
        box.addWidget(QLabel("Yerel Ollama modeli"))
        self.learning_model=QLineEdit("qwen2.5-coder:7b"); self.learning_model.setPlaceholderText("Örn. qwen2.5-coder:7b"); box.addWidget(self.learning_model)
        box.addWidget(QLabel("Yalnızca bu bilgisayardaki Ollama servisi kullanılır: http://127.0.0.1:11434",objectName="Muted"))
        self.learning_start=QPushButton("İlk öğrenme oturumunu başlat"); self.learning_start.setObjectName("Primary"); self.learning_start.clicked.connect(self._start_learning); box.addWidget(self.learning_start)
        self.learning_status=QTextEdit(); self.learning_status.setReadOnly(True); self.learning_status.setAcceptRichText(False); self.learning_status.setPlaceholderText("Oturum sonucu ve değerlendirme raporu burada görünecek."); layout.addWidget(card); layout.addWidget(self.learning_status,1)
        note=QLabel("Not: Bu işlem modelin mevcut bağlam içinde ders öğrenmesini ölçer. Model ağırlıklarını kalıcı olarak eğitmez.",objectName="Muted"); note.setWordWrap(True); layout.addWidget(note)
        return page
    def _start_learning(self):
        model=self.learning_model.text().strip()
        if not model:
            self.learning_status.setPlainText("Önce kurulu bir Ollama model adı gir.")
            return
        bundle_root=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[2]))
        pack=bundle_root/"docs"/"learning"/"foundations_stage_001.json"
        report=Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))/"learning-session-stage-001.json"
        if not pack.is_file():
            self.learning_status.setPlainText(f"Ders paketi bulunamadı: {pack}")
            return
        self.learning_start.setEnabled(False); self.learning_status.setPlainText("Ollama bağlantısı kuruluyor; Python ve JavaScript dersleri değerlendiriliyor…")
        self.learning_worker=LearningWorker(model_name=model,endpoint="http://127.0.0.1:11434",pack_path=pack,report_path=report,parent=self)
        self.learning_worker.completed.connect(self.learning_status.setPlainText)
        self.learning_worker.failed.connect(self.learning_status.setPlainText)
        self.learning_worker.finished.connect(self._learning_finished)
        self.learning_worker.start()
    def _learning_finished(self):
        self.learning_start.setEnabled(True)
        if self.learning_worker is not None:
            self.learning_worker.deleteLater()
            self.learning_worker=None
    def _settings_page(self):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,4,0,0); layout.addLayout(self._heading("Ayarlar","ARIA masaüstü ve bağlantı tercihleri."))
        rows=(("Sunucu bağlantısı",self.api_url or "Henüz sunucu adresi belirlenmedi. Bu nedenle ağ isteği gönderilmiyor."),("Öğrenme servisi","Programlama dersleri için yalnızca yerel Ollama adresi kullanılır: 127.0.0.1:11434."),("Gizlilik","Dosyalar ve mesajlar, gerçek servis bağlantısı kurulana kadar bu bilgisayarda kalır."),("Dil ve görünüm","Türkçe  ·  Koyu tema"),("Sürüm",f"ARIA Desktop {VERSION} · Windows x64"))
        for title,detail in rows:
            card=QFrame(); card.setObjectName("Card"); box=QVBoxLayout(card); box.setContentsMargins(20,16,20,16); box.addWidget(QLabel(title)); box.addWidget(QLabel(detail,objectName="Muted")); layout.addWidget(card)
        layout.addStretch(); return page
    def _choose_file(self):
        paths,_=QFileDialog.getOpenFileNames(self,"ARIA'ya dosya ekle","",SUPPORTED_FILES)
        for raw in paths:
            path=Path(raw)
            if hasattr(self,"file_list"): self.file_list.addItem(str(path))
            if hasattr(self,"messages"): append_plain_message(self.messages, "Sistem", f"Dosya seçildi: {path.name}")
    def _send_message(self):
        value=self.prompt.text().strip()
        if not value:return
        append_plain_message(self.messages, "Sen", value)
        append_plain_message(self.messages, "ARIA", "Sunucu adresi henüz tanımlanmadı. Güvenli şekilde hiçbir mesaj dışarı gönderilmedi; sunucu seçilip API bağlandığında sohbet etkinleşecek." if not self.api_url else "Sunucu adresi ayarlı, ancak sohbet API istemcisi henüz bağlanmadı. Şimdilik mesaj gönderilmedi.")
        self.prompt.clear()
def main():
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME); window=MainWindow(); window.show(); return app.exec()
if __name__=="__main__": raise SystemExit(main())
