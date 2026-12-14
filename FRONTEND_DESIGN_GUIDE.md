# Maersk Frontend Design Reference

This project reference summarizes the relevant visual guidance from the [Maersk DI frontend reference](https://vue3-test.maersk-innovation.com/en-US/guide/maersk.html#%E9%A2%9C%E8%89%B2%E9%83%A8%E5%88%86). It is a practical implementation summary, not a replacement for the source guide or the design tokens shipped with Maersk components.

## Brand and UI colors

| Token | Color | Suggested use |
|---|---|---|
| Blue-900-Dark | `#00243D` | Primary actions, selected controls, key brand emphasis |
| Blue-800 | `#003D6D` | Hover state for primary buttons |
| Blue-700 | `#005487` | Strong links and secondary emphasis |
| Blue-600-Dark | `#0073AB` | Interactive accents |
| Blue-400 | `#0CA0CE` | Focused input borders and active accents |
| Blue-300-Maersk | `#42B0D5` | Chart series and secondary data |
| Info-Light / Blue-50 | `#B5E0F5` | Focus ring and selected-state tint |
| Grey-900-Black | `#141414` | Primary text |
| Grey-600 | `#878787` | Secondary text |
| Grey-500 | `#B2B2B2` | Chart axes and separators |
| Grey-400 | `#CFCFCF` | Default input borders |
| Grey-300 | `#EDEDED` | Subtle surfaces and dividers |
| Success | `#40AB35` | Positive status |
| Warning | `#FFD029` | Warning status |
| Danger | `#B80012` | Error and negative status |

For multi-series charts, the guide also lists `#00243D`, `#CFCFCF`, `#FA6A55`, `#4DB5AB`, and `#EDEDED` alongside Maersk blue. Keep chart colors simple and consistent; order series according to their business meaning rather than arbitrarily.

## Component states

- Primary button: Blue-900-Dark by default and when active; Blue-800 on hover; use a 50%-opacity Blue-900-Dark treatment when disabled.
- Inputs: Grey-400 border by default, Grey-600 border on hover, Blue-400 border on focus, and Danger border for errors.
- Focused inputs and selected radio/checkbox controls use a `3px` `#B5E0F5` focus ring.
- Use semantic status colors consistently. Pair color with a text label or another visual cue so status is not communicated by color alone.

## Typography, spacing and charts

- Use Maersk Headline for headings and Maersk Text for body copy, with Arial as a fallback.
- Suggested body sizes are 16/24px, 14/20px and 12/16px; use weight 700 for emphasis.
- Use multiples of 4px for component sizing and spacing where practical.
- The guide recommends responsive breakpoints around 768px, 992px and 1200px.
- Chart guidance: use a consistent palette, 2px solid lines, 4px solid-circle markers, and 1px Grey-500 axes. Prefer meaningful category order and include the data source where applicable.

## Portfolio Overview application

- Use a white or cool-blue-tinted canvas, dark navy for primary actions, and restrained blue accents for navigation, selection and focus.
- Map On Track to Success, At Risk to Warning, and Off Track to Danger. Use pale semantic fills with readable foreground text for status pills.
- Use Blue-400 and the Info-Light focus ring on project search and filter controls.
- Keep migration-scope FTE distinct from manager effort or capacity; use blue for scope/progress visualizations and reserve semantic colors for RAG status.
