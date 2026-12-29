"""Ana pencere: giriş, kayıt ve ana ekran arasında geçiş (QStackedWidget).

Pencere yalnızca denetleyicilerle konuşur (bağımlılık enjeksiyonu): kimlik denetleyicisi ve oturum açılınca
sohbet denetleyicisi üreten fabrika dışarıdan verilir. Görünümler denetleyiciyi bilmez; sinyal yayarlar,
bağlantıyı burada pencere kurar.
"""
from PyQt6.QtWidgets import QApplication, QMainWindow, QStackedWidget
from PyQt6.QtCore import Qt

from .branding import logo_ikonu
from .chat_view import ChatView
from .login_view import LoginView
from .register_view import RegisterView
from .theme import stil

# Uygulama adı (Faz 8): Mühür — dijital imza ve bütünlük çağrışımı.
PENCERE_BASLIGI = "Mühür"


class MainWindow(QMainWindow):
    def __init__(self, auth, sohbet_fabrikasi) -> None:
        super().__init__()
        self.setWindowTitle(PENCERE_BASLIGI)
        self.setWindowIcon(logo_ikonu())          # bukalemun amblemi (görev çubuğu ve başlık çubuğu)
        self.apply_theme("koyu")
        self.resize(1200, 760)
        self.setMinimumSize(1000, 680)
        self._auth = auth
        self._sohbet_fabrikasi = sohbet_fabrikasi

        self.giris = LoginView()
        self.kayit = RegisterView()
        self.ana = ChatView()
        self.yigin = QStackedWidget()
        for w in (self.giris, self.kayit, self.ana):
            self.yigin.addWidget(w)
        self.setCentralWidget(self.yigin)

        # Görünüm -> denetleyici
        self.giris.giris_istendi.connect(auth.login)
        self.giris.unutma_istendi.connect(self._unut)
        self.giris.kayit_baglantisi.clicked.connect(self._kayda_git)
        self.kayit.kayit_istendi.connect(auth.register)
        self.kayit.girise_don.clicked.connect(self._girise_don)
        self.ana.kullanici_degistir.clicked.connect(self._kullanici_degistir)
        self.ana.tema_degisti.connect(self.apply_theme)
        self.ana.oturum_kilitlendi.connect(self._oturum_kilitlendi)

        # Denetleyici -> görünüm
        auth.yukleniyor.connect(self._yukleniyor)
        auth.giris_basarili.connect(self._giris_basarili)
        auth.giris_hatali.connect(self.giris.show_error)
        auth.giris_durumu.connect(self.giris.set_attempt_status)
        self.giris.durum_istendi.connect(lambda ad: self.giris.set_attempt_status(auth.login_status(ad)))
        auth.kayit_ilerleme.connect(self.kayit.set_progress)
        auth.kayit_basarili.connect(self._kayit_basarili)
        auth.kayit_hatali.connect(self.kayit.show_error)

        self.giris.set_accounts(auth.remembered())
        self.yigin.setCurrentWidget(self.giris)

    def apply_theme(self, tema: str) -> None:
        self.setStyleSheet(stil(tema))

    def _yukleniyor(self, mesgul: bool) -> None:
        self.giris.set_busy(mesgul)
        self.kayit.set_busy(mesgul)
        if mesgul:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def _giris_basarili(self, oturum) -> None:
        self.giris.login_succeeded()
        self.ana.set_controller(self._sohbet_fabrikasi(oturum))
        self.apply_theme(oturum.user.theme)          # tema kullanıcı başına saklanır
        self.yigin.setCurrentWidget(self.ana)

    def _kayit_basarili(self, kullanici_adi: str, _gorunen_ad: str) -> None:
        self.kayit.succeeded()
        self.giris.set_accounts(self._auth.remembered())
        self.giris.after_register(kullanici_adi)
        self.yigin.setCurrentWidget(self.giris)

    def _unut(self, kullanici_adi: str) -> None:
        self._auth.forget(kullanici_adi)
        self.giris.set_accounts(self._auth.remembered())

    def _kayda_git(self) -> None:
        self.kayit.reset()
        self.yigin.setCurrentWidget(self.kayit)
        self.kayit.giris_adi.setFocus()

    def _girise_don(self) -> None:
        self.yigin.setCurrentWidget(self.giris)

    def _kullanici_degistir(self) -> None:
        self.ana.clear()
        self.apply_theme("koyu")                    # giriş ekranı her zaman varsayılan temada
        self.giris.set_accounts(self._auth.remembered())
        self.yigin.setCurrentWidget(self.giris)

    def _oturum_kilitlendi(self) -> None:
        """Otomatik oturum kilidi: hareketsizlikte oturum kapatılır, anahtarlar bellekten bırakılır."""
        self._kullanici_degistir()
        self.giris.bilgi_etiketi.setText("🔒 Oturum hareketsizlik nedeniyle kilitlendi; anahtarlar bellekten "
                                         "bırakıldı. Devam etmek için yeniden giriş yapın.")

    def closeEvent(self, olay) -> None:
        self.ana.clear()     # pencere kapanırken de oturum anahtarları bırakılır
        super().closeEvent(olay)
