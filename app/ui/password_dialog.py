"""Parola değiştirme penceresi.

Yeni parola için yeni tuz üretilir ve iki RSA gizli anahtarı yeni paroladan türetilen anahtarla yeniden
şifrelenir (serviste). İşlem iki PBKDF2 içerdiği için arka planda çalışır; bu sırada pencere bekleme gösterir.
Pencere kapanınca parola alanları temizlenir.
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout

from app.controllers.auth_controller import PAROLA_MAX, PAROLA_MIN

from .animations import ParlamaEfekti
from .widgets import MesajEtiketi, alan, etiket


class PasswordDialog(QDialog):
    degistir_istendi = pyqtSignal(str, str, str)

    def __init__(self, ust=None) -> None:
        super().__init__(ust)
        self.setObjectName("kok")
        self.setWindowTitle("Parola değiştir")
        self.setModal(True)
        self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.setContentsMargins(30, 26, 30, 24); v.setSpacing(6)
        v.addWidget(etiket("HESAP GÜVENLİĞİ", "ust"))
        v.addWidget(etiket("Parola değiştir", "baslik"))
        v.addWidget(etiket("Gizli anahtarlarınız yeni parolanızla yeniden şifrelenir; kanallarınız ve eski "
                           "mesajlarınız etkilenmez.", "alt", sar=True))
        v.addSpacing(10)
        self.mevcut = alan("Mevcut parolanız", parola=True)
        self.yeni = alan(f"En az {PAROLA_MIN} karakter", parola=True)
        self.tekrar = alan("Yeni parolayı tekrar yazın", parola=True)
        for baslik, a in (("Mevcut parola", self.mevcut), ("Yeni parola", self.yeni), ("Yeni parola tekrar", self.tekrar)):
            a.setMaxLength(PAROLA_MAX)
            v.addWidget(etiket(baslik, "alanEtiket")); v.addWidget(a); v.addSpacing(4)
        self.bekleme = QProgressBar(); self.bekleme.setRange(0, 0); self.bekleme.setTextVisible(False)
        self.bekleme.hide(); v.addWidget(self.bekleme)
        self.hata_etiketi = MesajEtiketi("hataMetni"); v.addWidget(self.hata_etiketi)
        v.addSpacing(8)
        alt = QHBoxLayout()
        self.vazgec_dugmesi = QPushButton("Vazgeç"); self.vazgec_dugmesi.setObjectName("ikincil")
        self.kaydet_dugmesi = QPushButton("Parolayı değiştir")
        for d in (self.vazgec_dugmesi, self.kaydet_dugmesi):
            d.setCursor(Qt.CursorShape.PointingHandCursor)
        ParlamaEfekti(self.kaydet_dugmesi)
        ParlamaEfekti(self.vazgec_dugmesi, azami_bulaniklik=24, azami_alfa=90)
        alt.addWidget(self.vazgec_dugmesi); alt.addStretch(1); alt.addWidget(self.kaydet_dugmesi)
        v.addLayout(alt)

        self.vazgec_dugmesi.clicked.connect(self.reject)
        self.kaydet_dugmesi.clicked.connect(self._gonder)
        self.tekrar.returnPressed.connect(self._gonder)
        self.finished.connect(lambda _sonuc: self._temizle())

    def _gonder(self) -> None:
        self.hata_etiketi.clear()
        self.degistir_istendi.emit(self.mevcut.text(), self.yeni.text(), self.tekrar.text())

    def set_busy(self, mesgul: bool) -> None:
        for w in (self.mevcut, self.yeni, self.tekrar, self.kaydet_dugmesi, self.vazgec_dugmesi):
            w.setEnabled(not mesgul)
        self.bekleme.setVisible(mesgul)
        self.kaydet_dugmesi.setText("Anahtarlar yeniden şifreleniyor…" if mesgul else "Parolayı değiştir")

    def show_error(self, mesaj: str) -> None:
        self.hata_etiketi.setText("✗ " + mesaj)
        self.mevcut.clear(); self.mevcut.setFocus()

    def _temizle(self) -> None:
        for a in (self.mevcut, self.yeni, self.tekrar):
            a.clear()
        self.hata_etiketi.clear()
