"""Protect the official brand asset contract without invoking optional design tools."""
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    'logos/primary-logo': (930, 300),
    'logos/horizontal-wordmark': (930, 300),
    'logos/vertical-wordmark': (640, 600),
    'logos/logo-transparent': (930, 300),
    'logos/logo-light': (930, 300),
    'logos/logo-dark': (930, 300),
    'logos/logo-monochrome-black': (930, 300),
    'logos/logo-monochrome-white': (930, 300),
    'icons/product-icon': (512, 512),
    'icons/product-avatar': (512, 512),
    'banners/readme-banner-light': (1200, 360),
    'banners/readme-banner-dark': (1200, 360),
    'banners/social-preview': (1280, 640),
}


def test_asset_pairs_are_self_contained_and_dimensionally_consistent():
    for relative, size in ASSETS.items():
        base = ROOT / 'branding' / relative
        svg = ET.fromstring(base.with_suffix('.svg').read_bytes())
        assert (int(svg.attrib['width']), int(svg.attrib['height'])) == size
        title = svg.find('{http://www.w3.org/2000/svg}title')
        assert title is not None and title.text == 'Mann Memory'
        for element in svg.iter():
            assert element.tag not in {'{http://www.w3.org/2000/svg}script', '{http://www.w3.org/2000/svg}foreignObject'}
            for attribute, value in element.attrib.items():
                if attribute.endswith('href'):
                    assert value.startswith('data:image/png;base64,')
        png = base.with_suffix('.png').read_bytes()
        assert png[:8] == b'\x89PNG\r\n\x1a\n'
        assert struct.unpack('>II', png[16:24]) == size


def test_readme_theme_assets_and_brand_standards_are_linked():
    readme = (ROOT / 'README.md').read_text()
    assert 'prefers-color-scheme: dark' in readme
    assert 'prefers-color-scheme: light' in readme
    for variant in ('light', 'dark'):
        assert f'branding/banners/readme-banner-{variant}.svg' in readme
    assert 'Intelligent memory. Meaningful continuity.' in readme
    assert 'Remember. Understand. Evolve.' in readme
    assert 'docs/BRAND_GUIDELINES.md' in readme
    guidelines = (ROOT / 'docs/BRAND_GUIDELINES.md').read_text()
    for color in ('#E87924', '#20252B', '#12161C', '#A7B0BA', '#FFFFFF'):
        assert color in guidelines
    assert 'BRAND_GUIDELINES.md' in (ROOT / 'CONTRIBUTING.md').read_text()
    assert 'BRAND_GUIDELINES.md' in (ROOT / 'docs/documentation-style-guide.md').read_text()
