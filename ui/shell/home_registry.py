"""Modulo `ui/shell/home_registry.py` dedicato al registro estensibile dei moduli nella schermata Home."""
from __future__ import annotations

from dataclasses import dataclass
import threading
from typing import Any, Callable, Optional

from PyQt6.QtCore import QCoreApplication


def _home_tr(text: str) -> str:
    """Traduce una stringa letterale nel contesto della schermata iniziale (`_home_tr`).

    Args:
        text (str): Testo sorgente statico da tradurre.

    Returns:
        str: Testo tradotto nella lingua attiva dell'interfaccia.
    """
    return QCoreApplication.translate("HomeTab", text)


@dataclass(frozen=True)
class HomeCategorySpec:
    """Specifica dichiarativa di una sezione o categoria nella schermata Home (`HomeCategorySpec`).

    Attributes:
        category_id (str): Identificativo univoco della categoria (es. `'documents'`, `'operations'`).
        title_fn (Callable[[], str]): Funzione che restituisce il titolo tradotto della categoria.
        order (int): Priorità di ordinamento crescente nella pagina Home.
        accent_color (str): Colore esadecimale principale associato alla categoria.
    """

    category_id: str
    title_fn: Callable[[], str]
    order: int = 100
    accent_color: str = "#0284C7"


@dataclass(frozen=True)
class HomeTileSpec:
    """Specifica dichiarativa di un modulo/azione visualizzato come card nella schermata Home (`HomeTileSpec`).

    Attributes:
        tile_id (str): Identificativo univoco del modulo (es. `'breakfast.report'`).
        category_id (str): Identificativo della categoria di appartenenza.
        title_fn (Callable[[], str]): Funzione che restituisce l'etichetta principale tradotta.
        subtitle_fn (Callable[[], str]): Funzione che restituisce la descrizione breve tradotta.
        icon_path (str): Percorso relativo dell'icona SVG/raster nelle risorse di PaoloSoft.
        on_activate (Callable[[Any], None]): Callback invocata al clic passando l'istanza della shell principale.
        order (int): Ordine di visualizzazione all'interno della propria categoria.
        accent_color (str): Colore principale di bordo/accento della card.
        accent_bg (str): Colore di sfondo morbido per il contenitore dell'icona.
        shortcut (str): Scorciatoia da tastiera opzionale mostrata come badge (es. `'Ctrl+B'`).
        keywords (tuple[str, ...]): Parole chiave aggiuntive per la barra di ricerca rapida.
        is_visible (Optional[Callable[[], bool]]): Predicato opzionale per mostrare/nascondere dinamicamente la card.
    """

    tile_id: str
    category_id: str
    title_fn: Callable[[], str]
    subtitle_fn: Callable[[], str]
    icon_path: str
    on_activate: Callable[[Any], None]
    order: int = 100
    accent_color: str = "#0284C7"
    accent_bg: str = "#E0F2FE"
    shortcut: str = ""
    keywords: tuple[str, ...] = ()
    is_visible: Optional[Callable[[], bool]] = None


class HomeLauncherRegistry:
    """Registro thread-safe dei moduli e delle categorie esposte nella schermata Home (`HomeLauncherRegistry`).

    Attributes:
        _lock (threading.RLock): Lock rientrante a protezione delle collezioni registrate.
        _categories (dict[str, HomeCategorySpec]): Mappa delle categorie registrate indicizzata per `category_id`.
        _tiles (dict[str, HomeTileSpec]): Mappa dei moduli registrati indicizzata per `tile_id`.
        _defaults_registered (bool): Flag che evita registrazioni duplicate dei moduli predefiniti.
    """

    _lock = threading.RLock()
    _categories: dict[str, HomeCategorySpec] = {}
    _tiles: dict[str, HomeTileSpec] = {}
    _defaults_registered: bool = False

    @classmethod
    def register_category(cls, spec: HomeCategorySpec) -> None:
        """Registra o aggiorna una categoria della schermata Home (`register_category`).

        Args:
            spec (HomeCategorySpec): Specifica della categoria da aggiungere o sostituire.
        """
        with cls._lock:
            cls._categories[spec.category_id] = spec

    @classmethod
    def register_tile(cls, spec: HomeTileSpec) -> None:
        """Registra o aggiorna una card modulo nella schermata Home (`register_tile`).

        Args:
            spec (HomeTileSpec): Specifica della card da aggiungere o sostituire.
        """
        with cls._lock:
            cls._tiles[spec.tile_id] = spec

    @classmethod
    def unregister_tile(cls, tile_id: str) -> None:
        """Rimuove una card modulo registrata nella schermata Home (`unregister_tile`).

        Args:
            tile_id (str): Identificativo della card da rimuovere.
        """
        with cls._lock:
            cls._tiles.pop(tile_id, None)

    @classmethod
    def clear(cls) -> None:
        """Ripulisce tutte le categorie e le card registrate, principalmente per test isolati (`clear`)."""
        with cls._lock:
            cls._categories.clear()
            cls._tiles.clear()
            cls._defaults_registered = False

    @classmethod
    def ensure_defaults_registered(cls) -> None:
        """Garantisce che i moduli predefiniti di PaoloSoft siano registrati una sola volta (`ensure_defaults_registered`)."""
        with cls._lock:
            if cls._defaults_registered:
                return
            register_default_home_modules()
            cls._defaults_registered = True

    @classmethod
    def list_categories(cls) -> list[HomeCategorySpec]:
        """Restituisce tutte le categorie registrate ordinate per priorità (`list_categories`).

        Returns:
            list[HomeCategorySpec]: Elenco ordinato delle categorie della Home.
        """
        with cls._lock:
            cls.ensure_defaults_registered()
            return sorted(cls._categories.values(), key=lambda c: (c.order, c.category_id))

    @classmethod
    def list_tiles(
        cls,
        category_id: Optional[str] = None,
        *,
        include_hidden: bool = False,
    ) -> list[HomeTileSpec]:
        """Restituisce le card registrate filtrate per categoria e visibilità (`list_tiles`).

        Args:
            category_id (Optional[str]): Eventuale filtro sull'identificativo categoria.
            include_hidden (bool): Se `True`, include anche le card con `is_visible()` falso.

        Returns:
            list[HomeTileSpec]: Elenco ordinato delle specifiche card corrispondenti.
        """
        with cls._lock:
            cls.ensure_defaults_registered()
            items = list(cls._tiles.values())

        result: list[HomeTileSpec] = []
        for spec in items:
            if category_id is not None and spec.category_id != category_id:
                continue
            if not include_hidden and spec.is_visible is not None:
                try:
                    if not spec.is_visible():
                        continue
                except Exception:
                    continue
            result.append(spec)
        return sorted(result, key=lambda t: (t.order, t.tile_id))

    @classmethod
    def get_tile(cls, tile_id: str) -> Optional[HomeTileSpec]:
        """Recupera la specifica di una card dato il suo identificativo (`get_tile`).

        Args:
            tile_id (str): Identificativo univoco della card.

        Returns:
            Optional[HomeTileSpec]: Specifica trovata oppure `None`.
        """
        with cls._lock:
            cls.ensure_defaults_registered()
            return cls._tiles.get(tile_id)


def register_default_home_modules() -> None:
    """Registra le categorie e i moduli predefiniti di PaoloSoft nel launcher Home (`register_default_home_modules`)."""
    categories = (
        HomeCategorySpec(
            category_id="documents",
            title_fn=lambda: _home_tr("Documenti & Commerciale"),
            order=10,
            accent_color="#0284C7",
        ),
        HomeCategorySpec(
            category_id="operations",
            title_fn=lambda: _home_tr("Reparti & Operatività Hotel"),
            order=20,
            accent_color="#0D9488",
        ),
        HomeCategorySpec(
            category_id="system",
            title_fn=lambda: _home_tr("Automazioni & Sistema"),
            order=30,
            accent_color="#4F46E5",
        ),
    )
    for cat in categories:
        if cat.category_id not in HomeLauncherRegistry._categories:
            HomeLauncherRegistry.register_category(cat)

    default_tiles = (
        HomeTileSpec(
            tile_id="quotes.new",
            category_id="documents",
            order=10,
            title_fn=lambda: _home_tr("Nuovo Documento"),
            subtitle_fn=lambda: _home_tr("Crea un nuovo preventivo, opzione o conferma di soggiorno"),
            icon_path="assets/icons/modules/quotes_new.svg",
            accent_color="#0284C7",
            accent_bg="#E0F2FE",
            shortcut="Ctrl+N",
            keywords=("nuovo", "preventivo", "conferma", "opzione", "offerta", "quote", "new", "document", "crea"),
            on_activate=lambda shell: shell.create_new_document(),
        ),
        HomeTileSpec(
            tile_id="quotes.dashboard",
            category_id="documents",
            order=20,
            title_fn=lambda: _home_tr("Documenti: Dashboard"),
            subtitle_fn=lambda: _home_tr("Consulta, filtra, modifica, invia o esporta preventivi e conferme"),
            icon_path="assets/icons/modules/quotes_dashboard.svg",
            accent_color="#0369A1",
            accent_bg="#E0F2FE",
            shortcut="Ctrl+1",
            keywords=("dashboard", "documenti", "preventivi", "conferme", "archivio", "storico", "lista", "quotes"),
            on_activate=lambda shell: shell.show_dashboard(),
        ),
        HomeTileSpec(
            tile_id="breakfast.report",
            category_id="operations",
            order=10,
            title_fn=lambda: _home_tr("Colazioni"),
            subtitle_fn=lambda: _home_tr("Report giornaliero pasti, PDF per sala ed Excel settimanale"),
            icon_path="assets/icons/modules/breakfast.svg",
            accent_color="#D97706",
            accent_bg="#FEF3C7",
            shortcut="Ctrl+B",
            keywords=("colazioni", "colazione", "pasti", "breakfast", "mezza pensione", "ristorante", "sala", "excel"),
            on_activate=lambda shell: shell.show_breakfast_report(),
        ),
        HomeTileSpec(
            tile_id="housekeeping.report",
            category_id="operations",
            order=20,
            title_fn=lambda: _home_tr("Governante"),
            subtitle_fn=lambda: _home_tr("Situazione camere ai piani, arrivi, partenze e fermate"),
            icon_path="assets/icons/modules/housekeeping.svg",
            accent_color="#0D9488",
            accent_bg="#CCFBF1",
            shortcut="Ctrl+H",
            keywords=("governante", "camere", "housekeeping", "pulizie", "piani", "arrivi", "partenze", "fermate"),
            on_activate=lambda shell: shell.show_housekeeping_report(),
        ),
        HomeTileSpec(
            tile_id="checkin.mobile",
            category_id="operations",
            order=30,
            title_fn=lambda: _home_tr("Check-in Mobile"),
            subtitle_fn=lambda: _home_tr("Scansione documenti da smartphone, coda revisione e pairing QR"),
            icon_path="assets/icons/modules/checkin.svg",
            accent_color="#1D4ED8",
            accent_bg="#DBEAFE",
            shortcut="Ctrl+K",
            keywords=("check-in", "checkin", "smartphone", "iphone", "documenti", "ocr", "qr", "alloggi", "ospiti", "passaporto"),
            on_activate=lambda shell: shell.show_checkin_mobile(),
        ),
        HomeTileSpec(
            tile_id="night_audit.report",
            category_id="operations",
            order=40,
            title_fn=lambda: _home_tr("Addebiti Bar & Ristorante"),
            subtitle_fn=lambda: _home_tr("Controllo notturno biglietti, verifica reparti, totale Post-it e storico"),
            icon_path="assets/icons/modules/night_audit.svg",
            accent_color="#7C3AED",
            accent_bg="#EDE9FE",
            shortcut="Ctrl+E",
            keywords=(
                "night audit",
                "portiere",
                "notte",
                "bar",
                "ristorante",
                "bar piscina",
                "colazioni extra",
                "addebiti",
                "biglietti",
                "post-it",
                "reparti",
            ),
            on_activate=lambda shell: shell.show_night_audit_dialog(),
        ),
        HomeTileSpec(
            tile_id="credits_audit.report",
            category_id="operations",
            order=45,
            title_fn=lambda: _home_tr("Accrediti & Incassi"),
            subtitle_fn=lambda: _home_tr("Riscontro POS, verifica Teya on-demand, depositi, storni e storico"),
            icon_path="assets/icons/modules/credits_audit.svg",
            accent_color="#059669",
            accent_bg="#D1FAE5",
            shortcut="Ctrl+I",
            keywords=(
                "accrediti",
                "incassi",
                "pos",
                "teya",
                "carte",
                "scontrini",
                "depositi",
                "caparre",
                "bonifici",
                "contanti",
                "post-it",
            ),
            on_activate=lambda shell: shell.show_credits_audit_dialog(),
        ),
        HomeTileSpec(
            tile_id="system.scheduler",
            category_id="system",
            order=10,
            title_fn=lambda: _home_tr("Scheduling"),
            subtitle_fn=lambda: _home_tr("Pianifica task automatici, orari di invio e controlli"),
            icon_path="assets/icons/modules/scheduler.svg",
            accent_color="#4F46E5",
            accent_bg="#E0E7FF",
            shortcut="Ctrl+T",
            keywords=("scheduling", "scheduler", "automazioni", "task", "pianificazione", "windows", "cron", "orari"),
            on_activate=lambda shell: shell.open_settings_section("scheduler"),
        ),
        HomeTileSpec(
            tile_id="system.microservices",
            category_id="system",
            order=20,
            title_fn=lambda: _home_tr("Microservizi & Job"),
            subtitle_fn=lambda: _home_tr("Stato server, Bridge WhatsApp e cronologia esecuzioni"),
            icon_path="assets/icons/modules/microservices.svg",
            accent_color="#6366F1",
            accent_bg="#EEF2FF",
            shortcut="",
            keywords=("microservizi", "server", "job", "cronologia", "whatsapp", "bridge", "lan", "stato"),
            on_activate=lambda shell: shell.open_settings_section("microservices"),
        ),
        HomeTileSpec(
            tile_id="system.settings",
            category_id="system",
            order=30,
            title_fn=lambda: _home_tr("Impostazioni"),
            subtitle_fn=lambda: _home_tr("Cataloghi, listini, email, firme, PMS e configurazione"),
            icon_path="assets/icons/modules/settings.svg",
            accent_color="#475569",
            accent_bg="#F1F5F9",
            shortcut="",
            keywords=(
                "impostazioni",
                "settings",
                "configurazione",
                "camere",
                "listini",
                "email",
                "pms",
                "teya",
                "lingue",
                "pos",
                "catalogo pos",
                "ollama",
                "ai",
                "ocr",
            ),
            on_activate=lambda shell: shell.open_settings_section("general"),
        ),
    )
    for tile in default_tiles:
        if tile.tile_id not in HomeLauncherRegistry._tiles:
            HomeLauncherRegistry.register_tile(tile)
