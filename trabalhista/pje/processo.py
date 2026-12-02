"""Utilitários para o número de processo no padrão CNJ (NNNNNNN-DD.AAAA.J.TR.OOOO)."""
import re


def somente_digitos(numero: str) -> str:
    return re.sub(r"\D", "", numero or "")


def formatar_numero(numero: str) -> str:
    """Valida e devolve o número no formato CNJ. Lança ValueError se inválido."""
    d = somente_digitos(numero)
    if len(d) != 20:
        raise ValueError(
            "Número do processo inválido. Use o padrão CNJ, ex.: 0000011-34.2026.5.09.0651"
        )
    return f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"
