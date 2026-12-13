# Mann Memory visual identity

**Intelligent memory. Meaningful continuity.**

Developed and maintained by **MannIndustries**. Follow the
[brand guidelines](../docs/BRAND_GUIDELINES.md) for every future visual or editorial change.

## Approved previews

### Primary logo (light surface)

![Mann Memory primary logo](logos/logo-light.png)

### Dark surface

![Mann Memory dark-background logo](logos/logo-dark.png)

### Square product avatar

<img src="icons/product-avatar.png" alt="Mann Memory connected-knowledge icon" width="192" height="192">

### GitHub social preview

![Mann Memory social preview](banners/social-preview.png)

## Asset inventory

Each product asset below has an SVG source and a matching PNG export.
SVG typography is outlined, so GitHub does not need downloadable fonts.

| Asset | SVG | PNG | Use |
| --- | --- | --- | --- |
| Primary logo | [SVG](logos/primary-logo.svg) | [PNG](logos/primary-logo.png) | Default product lockup on light surfaces |
| Product icon | [SVG](icons/product-icon.svg) | [PNG](icons/product-icon.png) | Transparent square symbol |
| Horizontal wordmark | [SVG](logos/horizontal-wordmark.svg) | [PNG](logos/horizontal-wordmark.png) | Wide lockup with product name |
| Vertical wordmark | [SVG](logos/vertical-wordmark.svg) | [PNG](logos/vertical-wordmark.png) | Stacked lockup on white |
| Transparent logo | [SVG](logos/logo-transparent.svg) | [PNG](logos/logo-transparent.png) | Placement on compatible light surfaces |
| Light variant | [SVG](logos/logo-light.svg) | [PNG](logos/logo-light.png) | White background |
| Dark variant | [SVG](logos/logo-dark.svg) | [PNG](logos/logo-dark.png) | Charcoal background |
| Black monochrome | [SVG](logos/logo-monochrome-black.svg) | [PNG](logos/logo-monochrome-black.png) | Single-ink light-surface reproduction |
| White monochrome | [SVG](logos/logo-monochrome-white.svg) | [PNG](logos/logo-monochrome-white.png) | Single-ink dark-surface reproduction |
| README light banner | [SVG](banners/readme-banner-light.svg) | [PNG](banners/readme-banner-light.png) | 1200 × 360, theme-aware README |
| README dark banner | [SVG](banners/readme-banner-dark.svg) | [PNG](banners/readme-banner-dark.png) | 1200 × 360, theme-aware README |
| Social preview | [SVG](banners/social-preview.svg) | [PNG](banners/social-preview.png) | 1280 × 640, repository social image |
| Product avatar | [SVG](icons/product-avatar.svg) | [PNG](icons/product-avatar.png) | 512 × 512, circular-crop-safe |

The primary, horizontal, and transparent default lockups deliberately share geometry.
Do not improvise alternate marks for different integrations.

## Design and provenance

The connected-node M sits inside an open hexagonal orbit. The M links product
identity with a connected knowledge network; the open orbit conveys continuity.
The geometry and orange/graphite family complement the existing MI Linux
MannIndustries identity without replacing the corporate mark. The Talk bridge's
MannIndustries credit and independent-integration presentation are retained as
family conventions; no upstream logo is incorporated in the product symbol.

The corporate logo in [corporate/mannindustries-logo.png](corporate/mannindustries-logo.png)
is the existing, unmodified MannIndustries asset from the public
[MI Linux asset library](https://github.com/robertlmann02/mi-linux/blob/b25b6d2d48a26d191403b659c29b2c60f2422a59/website/assets/mannindustries-logo.png).
Its source Git blob is `e61de4aaa3cb1a4c9d6b70dfd8546d73bb570978`.
It appears on the white social card, where the original artwork remains legible.
Its established corporate colors are preserved; the new product artwork uses the
approved Mann Memory palette. Corporate provenance does not change license notices.

Letter outlines are generated from DejaVu Sans. DejaVu Fonts derives from Bitstream
Vera; see the [DejaVu font license](https://dejavu-fonts.github.io/License.html).
The font itself is not bundled; the applicable notice is retained in
[THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). Existing project MIT licensing and upstream
attribution are unchanged; no registered trademark status is asserted.

## Rebuilding artwork

On a design workstation with system DejaVu Sans installed:

```bash
uv run --no-project --with cairosvg==2.9.1 --with fonttools==4.69.1 python branding/generate_assets.py
```

Check installed tooling versions before relying on the version example. This
optional design command is not an application dependency, installation step,
or runtime hook. It writes only this asset library; never run it against private
memory databases or use real conversation data in artwork.

To set a repository social preview manually, use GitHub repository Settings →
General → Social preview → Edit → Upload an image, selecting
`banners/social-preview.png`. Publishing the file alone does not set that field.

**Remember. Understand. Evolve.**
