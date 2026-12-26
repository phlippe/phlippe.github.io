# phlippe.github.io

Personal website of **Phillip Lippe** — designed in the **Airy Modern** aesthetic and compiled from a single JSON source (`src/data/site.json`) using standard-library Python (`src/build.py`) with zero external CDNs, trackers, Hugo, or Node.js dependencies.

## Quick Start

Build both the deployable static site (`dist/`) and the self-contained offline preview (`preview.html`), with integrity checks:

```bash
python3 src/build.py --check
```

Serve the built static site locally:

```bash
python3 -m http.server 8000 --directory dist
```

Other build options:

```bash
python3 src/build.py --dist-only --check     # Build dist/ only (used by GitHub Actions)
python3 src/build.py --preview-only          # Build standalone preview.html only
```

## Updating Content

All content, releases, publications, tutorials, talks, experience, news, and feature toggles live in [`src/data/site.json`](src/data/site.json):

| Key | Default | Effect |
| --- | --- | --- |
| `site_url` | `https://phlippe.github.io` | Base URL for canonicals, OG tags, sitemap, and preview media links |
| `show_patents` | `true` | Show the Patents section on `/experience/` |
| `show_ellis_banner_on_home` | `false` | Show the 3-winner ELLIS banner on Home instead of the compact icon badge |
| `show_opinions_disclaimer` | `false` | Show "Opinions are my own." in the footer |
| `show_older_roles_expanded` | `false` | Expand the 4 earlier roles (2016–2019) on `/experience/` by default |
| `featured_release_group_ids` | `gemini`, `nano-banana`, `veo` | Release groups shown in Home's Featured row |
| `featured_publication_ids` | 5 IDs | Publications shown on Home |
| `featured_talk_ids` | 4 IDs | Talks shown on Home |
| `home_news_count` / `home_honors_count` | `5` / `2` | Number of News and Honors items shown on Home |
| `counts_as_of` / `cv_last_updated` | `Dec 2026` / `Sep 2025` | Footer snapshot label and CV metadata |

Long-form essay content lives in `src/posts/categorical-nf.html`. Legacy route redirects live in `src/data/redirects.json`.

## Deployment (GitHub Pages)

Pushing to `master` triggers [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml), which builds `dist/` with Python 3.12, asserts `dist/.nojekyll` exists and `dist/BISCUIT` does not (since `/BISCUIT/` is served from the sibling repository `phlippe/BISCUIT`), and deploys via GitHub Actions.

Make sure **Settings → Pages → Source** is set to **GitHub Actions**.

## Media Files (`media/`)

The 36 actively referenced PDFs live in `media/` (copied into `dist/media/` at build time):

- `Resume_Lippe.pdf`
- `Master_Thesis_Lippe.pdf`, `Bachelor_Thesis_Lippe.pdf`
- `BISCUIT_Slides.pdf`, `BISCUIT_Spotlight_Slides.pdf`, `BISCUIT_UAI_Poster.pdf`, `CARE_Series_BISCUIT_2024_02_22.pdf`, `OCIS_BISCUIT_2024_03_19.pdf`
- `CITRIS_Poster.pdf`, `CITRIS_Slides.pdf`, `iCITRIS_Poster_A0.pdf`, `Intervention_Design_Poster_A0.pdf`, `CID_CRL_Invited_Talk.pdf`, `ICAI_Meetup_CRL_2022_10_06.pdf`, `KAUST_Rising_Stars_CRL.pdf`, `UAI2022_CRL_Invited_Talk.pdf`, `ELLIS_CausalityMeetup_2024_12_04.pdf`
- `ENCO_CausalUAI_Camera_Ready.pdf`, `ENCO_Poster.pdf`, `ENCO_Slides.pdf`
- `CategoricalNF_Poster.pdf`, `CategoricalNF_Slides.pdf`
- `PDERefiner_F4LCD_Poster.pdf`, `PDERefiner_ReadingGroup_2023_08_28.pdf`, `PDERefiner_Slides.pdf`
- `DeepReasoning_Lippe.pdf`, `DeepReasoning_Poster.pdf`
- `HatefulMemes_NeurIPS2020.pdf`, `SIGIReCOM_Dialog_Slides.pdf`, `Nalmpantis_HCRL_paper.pdf`
- `ESSIR_2024_07_01.pdf`, `GDE_Talk_Intro_to_JAX_Flax_2022_12_06.pdf`, `Knowledge_Cafe_Intro_to_JAX_2024_06_11.pdf`
- `Master_AI_Introduction_Lippe.pdf`, `Master_AI_Overview_Lippe_2023_02_13.pdf`, `UvA_via_Life_as_PhD_2023_06_12.pdf`

## Typography & Licensing

Self-hosted **Google Sans** webfont subsets (`src/assets/fonts/`) are licensed under the SIL Open Font License 1.1 (`src/assets/fonts/OFL.txt`). Website source code is licensed under MIT (`LICENSE`).
