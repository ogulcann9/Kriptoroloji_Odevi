"""Uzun işlemlerin (giriş ~1,9 sn, kayıt ~3-4 sn) arayüzü dondurmadan çalıştırılması.

İki çalıştırıcı aynı arayüzü sunar: run(is_, basarili, hatali, ilerleme)
- ThreadRunner: işi bir QThread'de çalıştırır; sonuç ve ilerleme sinyallerle ANA iş parçacığına döner
  (Qt bileşenlerine yalnızca ana iş parçacığından dokunulabilir).
- ImmediateRunner: işi hemen, aynı iş parçacığında çalıştırır. Testler deterministik olsun diye kullanılır.
`is_` fonksiyonu tek argüman alır: ilerleme bildirmek için çağırabileceği `bildir(adim)` fonksiyonu.
"""
from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal, pyqtSlot


class ImmediateRunner:
    def run(self, is_, basarili, hatali, ilerleme=None) -> None:
        try:
            sonuc = is_(ilerleme or (lambda adim: None))
        except Exception as hata:   # noqa: BLE001 — hata denetleyiciye iletilir, orada sınıflandırılır
            hatali(hata)
        else:
            basarili(sonuc)


class _Isci(QThread):
    ilerledi = pyqtSignal(object)
    bitti = pyqtSignal(object)
    patladi = pyqtSignal(object)

    def __init__(self, is_) -> None:
        super().__init__()
        self._is = is_

    def run(self) -> None:   # arka plan iş parçacığında çalışır
        try:
            sonuc = self._is(self.ilerledi.emit)
        except Exception as hata:   # noqa: BLE001
            self.patladi.emit(hata)
        else:
            self.bitti.emit(sonuc)


class _Kopru(QObject):
    """Ana iş parçacığında yaşar; işçinin sinyallerini kuyruklu bağlantıyla alıp geri çağırmaları çalıştırır."""

    def __init__(self, basarili, hatali, ilerleme, temizle) -> None:
        super().__init__()
        self._basarili, self._hatali, self._ilerleme, self._temizle = basarili, hatali, ilerleme, temizle

    @pyqtSlot(object)
    def ilerle(self, adim) -> None:
        if self._ilerleme:
            self._ilerleme(adim)

    @pyqtSlot(object)
    def bitir(self, sonuc) -> None:
        self._temizle(self)
        self._basarili(sonuc)

    @pyqtSlot(object)
    def hata(self, hata) -> None:
        self._temizle(self)
        self._hatali(hata)


class ThreadRunner:
    def __init__(self) -> None:
        self._aktif: dict[_Kopru, _Isci] = {}    # çalışan iş parçacıkları çöp toplayıcıya gitmesin

    def run(self, is_, basarili, hatali, ilerleme=None) -> None:
        isci = _Isci(is_)
        kopru = _Kopru(basarili, hatali, ilerleme, self._birak)
        kuyruk = Qt.ConnectionType.QueuedConnection
        isci.ilerledi.connect(kopru.ilerle, kuyruk)
        isci.bitti.connect(kopru.bitir, kuyruk)
        isci.patladi.connect(kopru.hata, kuyruk)
        self._aktif[kopru] = isci
        isci.start()

    def _birak(self, kopru: _Kopru) -> None:
        isci = self._aktif.pop(kopru, None)
        if isci is not None:
            isci.wait()
            isci.deleteLater()

    def wait_all(self) -> None:
        """Pencere kapanırken yarım kalan iş parçacıklarını bekler."""
        for isci in list(self._aktif.values()):
            isci.wait()
