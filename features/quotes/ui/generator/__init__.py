"""Modulo `features/quotes/ui/generator/__init__.py` dedicato a inizializzazione (del modulo Preventivi e Conferme)."""
from PyQt6.QtWidgets import (
    QMessageBox,
    QInputDialog,
    QApplication,
    QWidget,
    QComboBox,
    QLineEdit,
    QDateEdit,
    QDateTimeEdit,
    QTimeEdit,
    QTextEdit,
    QDoubleSpinBox,
    QCheckBox,
    QPushButton,
    QLabel,
)
from PyQt6.QtCore import Qt, QDate, QTime, QDateTime

from features.quotes.domain.enums import DocumentKind, DiscountType, PricingLogic
from features.quotes.domain.value_objects import Language, GuestName, StayPeriod
from features.quotes.domain.document import Document
from features.quotes.domain.modes import WorkflowMode, WorkflowModeFactory

from features.quotes.ui.generator.tab import GeneratorTab
from features.quotes.ui.generator.scraping_controller import ScrapingWorker

__all__ = [
    "GeneratorTab",
    "ScrapingWorker",
    "QMessageBox",
    "QInputDialog",
    "QApplication",
    "Language",
    "DocumentKind",
    "DiscountType",
    "PricingLogic",
    "Document",
    "WorkflowMode",
    "WorkflowModeFactory",
]
