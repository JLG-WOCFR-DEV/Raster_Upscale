"""Confiance HTTPS embarquée, indépendante du Python de développement."""

import ssl

import certifi


class HTTPSConfigurationError(OSError):
    pass


def https_context() -> ssl.SSLContext:
    try:
        return ssl.create_default_context(cafile=certifi.where())
    except OSError as error:
        raise HTTPSConfigurationError(
            "Certificats HTTPS embarqués absents ou invalides ; reconstruire ou réinstaller l’app."
        ) from error
