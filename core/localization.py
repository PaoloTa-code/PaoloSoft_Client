"""Modulo `core/localization.py` dedicato a localizzazione (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations
from core.exceptions import InvalidLanguageCodeError

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True, slots=True)
class Language:
    """Classe `Language` che rappresenta e gestisce lingua (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
    """

    code: str = "IT"

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `Language`.

        Raises:
            InvalidLanguageCodeError: Se si verifica una condizione di errore gestita da `InvalidLanguageCodeError`.
        """
        raw = self.code.code if isinstance(self.code, Language) else str(self.code or "")
        normalized = raw.strip().upper()
        if not normalized:
            raise InvalidLanguageCodeError("Language code cannot be empty.")
        object.__setattr__(self, "code", normalized)

    @property
    def value(self) -> str:
        """Esegue l'operazione di valore (`value`) di `Language`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.code

    def __str__(self) -> str:
        """Restituisce la rappresentazione testuale leggibile dell'istanza di `Language`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.code


Language.IT = Language("IT")  # type: ignore[attr-defined]
Language.EN = Language("EN")  # type: ignore[attr-defined]
Language.FR = Language("FR")  # type: ignore[attr-defined]
Language.ES = Language("ES")  # type: ignore[attr-defined]


@dataclass(frozen=True, slots=True)
class LocalizedText:
    """Classe `LocalizedText` che rappresenta e gestisce localizzato testo (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        entries (tuple[tuple[str, str], ...]): Parametro relativo a voci (`entries`).
    """

    entries: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_dict(cls, mapping: Optional[dict[str, Optional[str]]] = None) -> "LocalizedText":
        """Esegue l'operazione di da dizionario (`from_dict`) di `LocalizedText`.

        Args:
            mapping (Optional[dict[str, Optional[str]]]): Parametro relativo a mappatura (`mapping`).

        Returns:
            'LocalizedText': Istanza di `'LocalizedText'` risultante dall'esecuzione.
        """
        if not mapping:
            return cls(())
        cleaned = tuple(
            (str(k).strip().upper(), str(v))
            for k, v in mapping.items()
            if k and v is not None and str(v).strip() != ""
        )
        return cls(cleaned)

    def to_dict(self) -> dict[str, str]:
        """Esegue l'operazione di a dizionario (`to_dict`) di `LocalizedText`.

        Returns:
            dict[str, str]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return dict(self.entries)

    def get(self, lang: str = "IT", fallback: str = "IT") -> str:
        """Esegue l'operazione di recupero (`get`) di `LocalizedText`.

        Args:
            lang (str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            fallback (str): Parametro relativo a fallback (`fallback`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        lang_key = (lang.value if hasattr(lang, "value") else str(lang or "IT")).strip().upper()
        fallback_key = (fallback.value if hasattr(fallback, "value") else str(fallback or "IT")).strip().upper()
        lookup = dict(self.entries)
        if lang_key in lookup and lookup[lang_key].strip():
            return lookup[lang_key]
        if fallback_key in lookup and lookup[fallback_key].strip():
            return lookup[fallback_key]
        for _, val in self.entries:
            if val.strip():
                return val
        return ""

    def with_translation(self, lang: str, text: Optional[str]) -> "LocalizedText":
        """Esegue l'operazione di con traduzione (`with_translation`) di `LocalizedText`.

        Args:
            lang (str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            text (Optional[str]): Stringa di testo da analizzare, formattare o visualizzare.

        Returns:
            'LocalizedText': Istanza di `'LocalizedText'` risultante dall'esecuzione.
        """
        lang_key = (lang.value if hasattr(lang, "value") else str(lang)).strip().upper()
        current = dict(self.entries)
        if text is None or str(text).strip() == "":
            current.pop(lang_key, None)
        else:
            current[lang_key] = str(text)
        return self.from_dict(current)
