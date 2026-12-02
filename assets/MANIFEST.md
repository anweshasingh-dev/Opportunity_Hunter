# Visual asset manifest and component plan

The attached screenshots are visual references only. They are not redistributed as app assets because their reuse licences are unknown.

The remaining Open Doodles illustration has its original pink accent changed to the app's yellow. The CC0 licence permits this edit.

| Asset | Verified source | Placement | Format | Integration | Licence |
| --- | --- | --- | --- | --- | --- |
| Ghostsmart animation | User-supplied `Ghostsmart.lottie` | Discover welcome panel | `animations/Ghostsmart.lottie` | Local archive in `st.html` using the official dotLottie web component | User-provided asset; redistribution licence not specified |
| Open Mail animation | User-supplied `Open Mail.lottie` | Applications empty state | `animations/open-mail.lottie` | Local archive in `st.html` using the official dotLottie web component | User-provided asset; redistribution licence not specified |
| Compass animation | User-supplied `Compass.lottie` | Sidebar brand beside Opportunity Hunter | `animations/Compass.lottie` | Local archive in `st.html` using the official dotLottie web component | User-provided asset; redistribution licence not specified |
| Sitting reading illustration | https://opendoodles.s3-us-west-1.amazonaws.com/sitting-reading.svg | Saved empty state | `illustrations/sitting-reading.svg` | Local `st.image` | Open Doodles CC0 |
| Lucide compass | https://raw.githubusercontent.com/lucide-icons/lucide/main/icons/compass.svg | Browser tab icon | `icons/compass.svg` | Local `st.set_page_config` favicon | Lucide ISC, https://lucide.dev/license/ |
| dotLottie player | https://unpkg.com/@lottiefiles/dotlottie-wc@0.9.28/dist/dotlottie-wc.js | Renders the Discover animation | JavaScript module | Pinned official LottieFiles web component | MIT, https://github.com/LottieFiles/dotlottie-web |
| Fraunces, DM Sans, Caveat | https://fonts.google.com/specimen/Fraunces ; https://fonts.google.com/specimen/DM+Sans ; https://fonts.google.com/specimen/Caveat | Headings, body, accent | Web fonts | Streamlit theme and CSS | Google Fonts OFL; served by Google Fonts |

## Components

| Existing component | Design treatment | Behaviour |
| --- | --- | --- |
| Top navigation and sidebar | Cream paper, dark outline, compact brand lockup | Existing `st.navigation` and scenario date |
| Discover recommendation lanes | Ink outlined cards, yellow primary actions, blue secondary surfaces | Existing filters, lane sorting, actions |
| Find opportunities and Live sources | Shared title treatment and form surfaces | Existing search, review and import |
| Profile | Paper form panel and evidence table | Existing verified profile editing |
| Saved | Shared opportunity cards and illustrated empty state | Existing bookmarks and application start |
| Applications | Notebook-like checklist cards and evidence expanders | Existing state persistence |
| Activity | Timeline cards | Existing audit events |

The existing native Streamlit widgets cover the interactive controls. The official dotLottie web component renders only the supplied animation. The supplied pixel art reference has no verified redistribution licence; it remains a style reference until a licensed pixel asset is selected.
