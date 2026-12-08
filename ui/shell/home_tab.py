"""Modulo `ui/shell/home_tab.py` dedicato alla schermata iniziale a card dei moduli di PaoloSoft."""
from __future__ import annotations

import os
from typing import Callable, Optional

from PyQt6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from core.property_profile import get_property_profile
from ui.shell.home_registry import (
    HomeCategorySpec,
    HomeLauncherRegistry,
    HomeTileSpec,
)


class FlowLayout(QLayout):
    """Layout adattivo a flusso che dispone le card su più righe in base alla larghezza disponibile (`FlowLayout`).

    Attributes:
        _items (list[QLayoutItem]): Elementi gestiti dal layout.
        _h_space (int): Spaziatura orizzontale tra gli elementi in pixel.
        _v_space (int): Spaziatura verticale tra le righe in pixel.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        margin: int = 0,
        h_spacing: int = 16,
        v_spacing: int = 16,
    ) -> None:
        """Inizializza una nuova istanza di `FlowLayout` configurando margini e spaziature.

        Args:
            parent (Optional[QWidget]): Widget contenitore opzionale.
            margin (int): Margine interno espresso in pixel.
            h_spacing (int): Spaziatura orizzontale tra card in pixel.
            v_spacing (int): Spaziatura verticale tra righe in pixel.
        """
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item: QLayoutItem) -> None:
        """Aggiunge un elemento al layout a flusso (`addItem`).

        Args:
            item (QLayoutItem): Elemento layout da accodare.
        """
        self._items.append(item)

    def horizontalSpacing(self) -> int:
        """Restituisce la spaziatura orizzontale configurata (`horizontalSpacing`).

        Returns:
            int: Spaziatura orizzontale in pixel.
        """
        return self._h_space

    def verticalSpacing(self) -> int:
        """Restituisce la spaziatura verticale configurata (`verticalSpacing`).

        Returns:
            int: Spaziatura verticale in pixel.
        """
        return self._v_space

    def count(self) -> int:
        """Restituisce il numero totale di elementi contenuti (`count`).

        Returns:
            int: Conteggio degli elementi.
        """
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:
        """Restituisce l'elemento all'indice specificato senza rimuoverlo (`itemAt`).

        Args:
            index (int): Indice posizionale richiesto.

        Returns:
            Optional[QLayoutItem]: Elemento trovato oppure `None` se fuori intervallo.
        """
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:
        """Rimuove e restituisce l'elemento all'indice specificato (`takeAt`).

        Args:
            index (int): Indice posizionale da estrarre.

        Returns:
            Optional[QLayoutItem]: Elemento rimosso oppure `None` se fuori intervallo.
        """
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:
        """Indica le direzioni di espansione supportate dal layout (`expandingDirections`).

        Returns:
            Qt.Orientation: Nessuna espansione forzata automatica.
        """
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        """Specifica che l'altezza richiesta dipende dalla larghezza corrente (`hasHeightForWidth`).

        Returns:
            bool: Sempre `True`.
        """
        return True

    def heightForWidth(self, width: int) -> int:
        """Calcola l'altezza necessaria per disporre gli elementi visibili nella larghezza data (`heightForWidth`).

        Args:
            width (int): Larghezza disponibile in pixel.

        Returns:
            int: Altezza complessiva stimata in pixel.
        """
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        """Posiziona effettivamente tutti gli elementi nel rettangolo assegnato (`setGeometry`).

        Args:
            rect (QRect): Rettangolo geometrico assegnato al layout.
        """
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        """Restituisce la dimensione consigliata del layout (`sizeHint`).

        Returns:
            QSize: Dimensione minima consigliata.
        """
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        """Calcola la dimensione minima necessaria per contenere le card più grandi (`minimumSize`).

        Returns:
            QSize: Dimensione minima comprensiva dei margini.
        """
        size = QSize()
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        """Calcola o applica la disposizione riga per riga degli elementi visibili (`_do_layout`).

        Args:
            rect (QRect): Area utile disponibile per il posizionamento.
            test_only (bool): Se `True`, calcola solo l'altezza senza spostare i widget.

        Returns:
            int: Altezza totale occupata in pixel.
        """
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0

        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue

            item_size = item.sizeHint()
            next_x = x + item_size.width() + self._h_space
            if line_height > 0 and next_x - self._h_space > effective.right() + 1:
                x = effective.x()
                y = y + line_height + self._v_space
                next_x = x + item_size.width() + self._h_space
                line_height = 0

            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), item_size))

            x = next_x
            line_height = max(line_height, item_size.height())

        return y + line_height - rect.y() + margins.bottom()


class HomeTileButton(QPushButton):
    """Pulsante a card grande con icona, etichetta, sottotitolo e scorciatoia per la Home (`HomeTileButton`).

    Attributes:
        spec (HomeTileSpec): Specifica del modulo associata alla card.
        _icon_label (QLabel): Etichetta grafica che ospita l'icona del modulo.
        _shortcut_label (QLabel): Badge discreto con l'eventuale scorciatoia da tastiera.
        _title_label (QLabel): Etichetta principale del modulo.
        _subtitle_label (QLabel): Descrizione breve sotto al titolo.
    """

    TILE_WIDTH = 248
    TILE_HEIGHT = 152

    def __init__(self, spec: HomeTileSpec, parent: Optional[QWidget] = None) -> None:
        """Inizializza una nuova card grafica cliccabile a partire dalla specifica `spec`.

        Args:
            spec (HomeTileSpec): Specifica del modulo da rappresentare.
            parent (Optional[QWidget]): Widget contenitore opzionale.
        """
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("homeTileButton")
        self.setProperty("tileId", spec.tile_id)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.TILE_WIDTH, self.TILE_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self.setStyleSheet(
            f"""
            QPushButton#homeTileButton {{
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
                padding: 0px;
                text-align: left;
            }}
            QPushButton#homeTileButton:hover {{
                background-color: #F8FAFC;
                border: 2px solid {spec.accent_color};
            }}
            QPushButton#homeTileButton:pressed {{
                background-color: {spec.accent_bg};
                border: 2px solid {spec.accent_color};
            }}
            QPushButton#homeTileButton:focus {{
                border: 2px solid {spec.accent_color};
            }}
            QToolTip {{
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #94A3B8;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        icon_box = QFrame()
        icon_box.setFixedSize(48, 48)
        icon_box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        icon_box.setStyleSheet(
            f"background-color: {spec.accent_bg}; border: none; border-radius: 10px;"
        )
        icon_box_layout = QVBoxLayout(icon_box)
        icon_box_layout.setContentsMargins(0, 0, 0, 0)
        icon_box_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._icon_label = QLabel()
        self._icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._icon_label.setStyleSheet("background: transparent; border: none;")
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        abs_icon = resource_path(spec.icon_path)
        if os.path.exists(abs_icon):
            pixmap = QIcon(abs_icon).pixmap(QSize(28, 28))
            self._icon_label.setPixmap(pixmap)
        icon_box_layout.addWidget(self._icon_label)
        top_row.addWidget(icon_box)
        top_row.addStretch()

        self._shortcut_label = QLabel(spec.shortcut or "")
        self._shortcut_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._shortcut_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._shortcut_label.setStyleSheet(
            "background-color: #F1F5F9; color: #475569; border: 1px solid #E2E8F0; "
            "border-radius: 5px; padding: 2px 7px; font-size: 11px; font-weight: 600;"
        )
        self._shortcut_label.setVisible(bool(spec.shortcut))
        top_row.addWidget(self._shortcut_label, 0, Qt.AlignmentFlag.AlignTop)

        root.addLayout(top_row)

        self._title_label = QLabel()
        self._title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            "background: transparent; border: none; color: #0F172A; font-size: 14px; font-weight: 700;"
        )
        root.addWidget(self._title_label)

        self._subtitle_label = QLabel()
        self._subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._subtitle_label.setStyleSheet(
            "background: transparent; border: none; color: #64748B; font-size: 11px; font-weight: 400;"
        )
        root.addWidget(self._subtitle_label, 1)

        self.refresh_texts()

    def refresh_texts(self) -> None:
        """Aggiorna titolo, sottotitolo e tooltip della card nella lingua corrente (`refresh_texts`)."""
        title = self.spec.title_fn()
        subtitle = self.spec.subtitle_fn()
        self._title_label.setText(title)
        self._subtitle_label.setText(subtitle)
        tooltip = f"{title} — {subtitle}" if subtitle else title
        if self.spec.shortcut:
            tooltip = f"{tooltip} ({self.spec.shortcut})"
        self.setToolTip(tooltip)

    def matches_query(self, query: str) -> bool:
        """Verifica se la card corrisponde al testo cercato nella barra di filtro (`matches_query`).

        Args:
            query (str): Testo di ricerca normalizzato in minuscolo.

        Returns:
            bool: `True` se la card va mostrata, `False` altrimenti.
        """
        if not query:
            return True
        haystack = " ".join(
            [
                self.spec.title_fn().lower(),
                self.spec.subtitle_fn().lower(),
                self.spec.tile_id.lower(),
                *(kw.lower() for kw in self.spec.keywords),
            ]
        )
        return query in haystack


class _HomeCategorySection(QWidget):
    """Sezione visiva della Home contenente l'intestazione di categoria e il flusso di card (`_HomeCategorySection`).

    Attributes:
        category (HomeCategorySpec): Specifica della categoria rappresentata.
        header_label (QLabel): Etichetta titolo della sezione.
        flow_layout (FlowLayout): Layout adattivo delle card appartenenti alla categoria.
        tile_buttons (list[HomeTileButton]): Elenco delle card figlie contenute nella sezione.
    """

    def __init__(
        self,
        category: HomeCategorySpec,
        tiles: list[HomeTileSpec],
        on_tile_clicked: Callable[[HomeTileSpec], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza una sezione di categoria popolando le card dei relativi moduli.

        Args:
            category (HomeCategorySpec): Specifica della categoria.
            tiles (list[HomeTileSpec]): Moduli appartenenti alla categoria.
            on_tile_clicked (Callable[[HomeTileSpec], None]): Callback invocata al clic su una card.
            parent (Optional[QWidget]): Widget contenitore opzionale.
        """
        super().__init__(parent)
        self.category = category
        self.tile_buttons: list[HomeTileButton] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        self.header_label = QLabel()
        self.header_label.setStyleSheet(
            f"color: #1E293B; font-size: 13px; font-weight: 700; "
            f"padding-left: 8px; border-left: 3px solid {category.accent_color}; "
            f"background: transparent;"
        )
        root.addWidget(self.header_label)

        tiles_host = QWidget()
        tiles_host.setStyleSheet("background: transparent;")
        self.flow_layout = FlowLayout(tiles_host, margin=0, h_spacing=16, v_spacing=16)

        for spec in tiles:
            btn = HomeTileButton(spec, parent=tiles_host)
            btn.clicked.connect(lambda _checked=False, s=spec: on_tile_clicked(s))
            self.flow_layout.addWidget(btn)
            self.tile_buttons.append(btn)

        root.addWidget(tiles_host)
        self.refresh_texts()

    def refresh_texts(self) -> None:
        """Aggiorna il titolo della categoria e i testi di tutte le card figlie (`refresh_texts`)."""
        self.header_label.setText(self.category.title_fn())
        for btn in self.tile_buttons:
            btn.refresh_texts()

    def apply_filter(self, query: str) -> int:
        """Filtra le card della sezione nascondendo l'intera categoria se non ci sono risultati (`apply_filter`).

        Args:
            query (str): Testo di ricerca normalizzato in minuscolo.

        Returns:
            int: Numero di card rimaste visibili nella sezione.
        """
        visible_count = 0
        for btn in self.tile_buttons:
            matches = btn.matches_query(query)
            btn.setVisible(matches)
            if matches:
                visible_count += 1
        self.setVisible(visible_count > 0)
        self.flow_layout.invalidate()
        return visible_count


class HomeTab(QWidget):
    """Schermata iniziale a card dei moduli di PaoloSoft con ricerca rapida e registro estensibile (`HomeTab`).

    Attributes:
        _on_activate_tile (Callable[[HomeTileSpec], None]): Callback eseguita alla selezione di una card.
        _sections (list[_HomeCategorySection]): Sezioni di categoria attualmente renderizzate.
        _hotel_label (QLabel): Intestazione con il nome della struttura alberghiera.
        _subtitle_label (QLabel): Sottotitolo operativo sotto al nome della struttura.
        search_input (QLineEdit): Campo di ricerca rapida per filtrare moduli e future funzionalità.
        _empty_state_label (QLabel): Messaggio mostrato quando la ricerca non produce corrispondenze.
        _sections_layout (QVBoxLayout): Contenitore verticale delle sezioni di categoria.
    """

    def __init__(
        self,
        on_activate_tile: Callable[[HomeTileSpec], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la schermata Home costruendo header, barra di ricerca e griglia categorie.

        Args:
            on_activate_tile (Callable[[HomeTileSpec], None]): Callback chiamata quando l'utente clicca una card.
            parent (Optional[QWidget]): Widget contenitore opzionale.
        """
        super().__init__(parent)
        self._on_activate_tile = on_activate_tile
        self._sections: list[_HomeCategorySection] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background-color: #F8F9FA; border: none; }")
        outer.addWidget(scroll)

        content = QWidget()
        content.setStyleSheet("background-color: #F8F9FA;")
        root = QVBoxLayout(content)
        root.setContentsMargins(32, 26, 32, 32)
        root.setSpacing(22)

        # Header banner
        header_card = QFrame()
        header_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; }"
        )
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(22, 18, 22, 18)
        header_layout.setSpacing(16)

        from ui.shell.app_icon import get_app_icon_png_path

        brand_icon_path = get_app_icon_png_path()
        if brand_icon_path and os.path.isfile(brand_icon_path):
            brand_lbl = QLabel()
            brand_lbl.setFixedSize(46, 46)
            brand_lbl.setStyleSheet("background: transparent; border: none;")
            brand_lbl.setPixmap(
                QPixmap(brand_icon_path).scaled(
                    46,
                    46,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            header_layout.addWidget(brand_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)

        hotel_name = get_property_profile().short_hotel_name or "PaoloSoft"
        self._hotel_label = QLabel(hotel_name)
        self._hotel_label.setStyleSheet(
            "background: transparent; border: none; color: #0F172A; font-size: 20px; font-weight: 700;"
        )
        self._subtitle_label = QLabel()
        self._subtitle_label.setStyleSheet(
            "background: transparent; border: none; color: #64748B; font-size: 13px;"
        )
        title_col.addWidget(self._hotel_label)
        title_col.addWidget(self._subtitle_label)
        header_layout.addLayout(title_col, 1)

        self.search_input = QLineEdit()
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFixedWidth(300)
        self.search_input.setStyleSheet(
            "QLineEdit { background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; "
            "padding: 8px 12px; font-size: 13px; max-width: 340px; } "
            "QLineEdit:focus { background-color: #FFFFFF; border: 1px solid #0284C7; }"
        )
        self.search_input.textChanged.connect(self._apply_filter)
        header_layout.addWidget(self.search_input, 0, Qt.AlignmentFlag.AlignVCenter)

        root.addWidget(header_card)

        # Dynamic category sections container
        self._sections_layout = QVBoxLayout()
        self._sections_layout.setContentsMargins(0, 0, 0, 0)
        self._sections_layout.setSpacing(22)
        root.addLayout(self._sections_layout)

        self._empty_state_label = QLabel()
        self._empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_state_label.setStyleSheet(
            "color: #64748B; font-size: 14px; padding: 36px; background: transparent;"
        )
        self._empty_state_label.setVisible(False)
        root.addWidget(self._empty_state_label)

        root.addStretch(1)
        scroll.setWidget(content)

        self.rebuild_modules()
        self.retranslate_ui()

    def set_hotel_name(self, hotel_name: str) -> None:
        """Aggiorna dinamicamente il nome della struttura mostrato nell'intestazione (`set_hotel_name`).

        Args:
            hotel_name (str): Nome struttura da visualizzare se non vuoto.
        """
        cleaned = (hotel_name or "").strip()
        if cleaned:
            self._hotel_label.setText(cleaned)

    def rebuild_modules(self) -> None:
        """Ricostruisce le sezioni e le card leggendo lo stato aggiornato di `HomeLauncherRegistry` (`rebuild_modules`)."""
        for section in self._sections:
            self._sections_layout.removeWidget(section)
            section.deleteLater()
        self._sections.clear()

        categories = HomeLauncherRegistry.list_categories()
        known_cat_ids = {cat.category_id for cat in categories}
        all_tiles = HomeLauncherRegistry.list_tiles()

        for cat in categories:
            cat_tiles = [t for t in all_tiles if t.category_id == cat.category_id]
            if not cat_tiles:
                continue
            section = _HomeCategorySection(
                cat,
                cat_tiles,
                on_tile_clicked=self._on_activate_tile,
                parent=self,
            )
            self._sections_layout.addWidget(section)
            self._sections.append(section)

        # Eventuali card registrate con categoria non ancora censita esplicitamente
        orphan_tiles = [t for t in all_tiles if t.category_id not in known_cat_ids]
        if orphan_tiles:
            fallback_cat = HomeCategorySpec(
                category_id="other",
                title_fn=lambda: self.tr("Altri Moduli"),
                order=999,
                accent_color="#475569",
            )
            section = _HomeCategorySection(
                fallback_cat,
                orphan_tiles,
                on_tile_clicked=self._on_activate_tile,
                parent=self,
            )
            self._sections_layout.addWidget(section)
            self._sections.append(section)

        self._apply_filter(self.search_input.text())

    def get_tile_button(self, tile_id: str) -> Optional[HomeTileButton]:
        """Restituisce il widget `HomeTileButton` associato a `tile_id` se presente (`get_tile_button`).

        Args:
            tile_id (str): Identificativo univoco del modulo.

        Returns:
            Optional[HomeTileButton]: Pulsante card trovato oppure `None`.
        """
        for section in self._sections:
            for btn in section.tile_buttons:
                if btn.spec.tile_id == tile_id:
                    return btn
        return None

    def _apply_filter(self, raw_query: str) -> None:
        """Filtra le card visibili in base al testo inserito nella barra di ricerca (`_apply_filter`).

        Args:
            raw_query (str): Testo inserito dall'operatore.
        """
        query = (raw_query or "").strip().lower()
        total_visible = 0
        for section in self._sections:
            total_visible += section.apply_filter(query)
        self._empty_state_label.setVisible(total_visible == 0)

    def changeEvent(self, event: QEvent) -> None:
        """Intercetta il cambio lingua Qt per aggiornare i testi della Home (`changeEvent`).

        Args:
            event (QEvent): Evento PyQt6 ricevuto dal widget.
        """
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        """Aggiorna dinamicamente tutti i testi traducibili della schermata Home (`retranslate_ui`)."""
        self._subtitle_label.setText(
            self.tr("Seleziona un componente di PaoloSoft per iniziare")
        )
        self.search_input.setPlaceholderText(self.tr("🔍 Cerca modulo o funzione..."))
        self._empty_state_label.setText(
            self.tr("Nessun modulo corrisponde alla ricerca inserita.")
        )
        for section in self._sections:
            section.refresh_texts()
