"""Asset source providers (Pexels, Unsplash, Pixabay, Freesound, etc.).

Each provider discovers media assets via an external API without
downloading media files.  Downloading is the responsibility of
``RemoteResolver`` in ``docshort.assets.resolver``.
"""

from docshort.assets.sources.freesound import FreesoundAsset, FreesoundProvider
from docshort.assets.sources.pexels import PexelsAsset, PexelsProvider
from docshort.assets.sources.pixabay import PixabayAsset, PixabayProvider
from docshort.assets.sources.unsplash import UnsplashAsset, UnsplashProvider

__all__ = [
    "FreesoundAsset",
    "FreesoundProvider",
    "PexelsAsset",
    "PexelsProvider",
    "PixabayAsset",
    "PixabayProvider",
    "UnsplashAsset",
    "UnsplashProvider",
]
