# One-Page Guide: API vs. Complete Application, and Which Framework to Use

## API vs. complete application

| | **API (backend service)** | **Complete application** |
|---|---|---|
| **What it is** | Exposes functionality as endpoints (usually JSON over HTTP). No opinion on the UI. | Bundles UI, logic, and often data/auth into one product users open directly. |
| **Consumer** | Other software: mobile apps, front-ends, other services, partners. | Humans in a browser. |
| **Choose it when** | Several clients need the same logic; a separate front-end team exists; you are serving an ML model to other systems; you need to scale/version independently. | You need something people can use *now*; the audience is internal or small; you are validating an idea or demoing a model. |
| **Cost** | A UI must still be built separately. | Harder to reuse from other clients; UI and logic are coupled. |

**Rule of thumb:** if a *machine* is the customer, build an API. If a *person* is the customer and speed matters, build an application. Many real systems do both: an API core with a thin app on top.

## When to use each framework

- **FastAPI: API-first.** Async, automatic validation (Pydantic) and auto-generated OpenAPI docs at `/docs`. Best choice for ML model serving and modern microservices.
- **Flask: lightweight and flexible.** A small core you extend with plugins. Good for small APIs, simple sites, and prototypes where you want to choose your own components.
- **Django: full-stack, batteries included.** ORM, admin panel, auth, forms, migrations. Best for data-driven web products and content/business apps that will grow.
- **Streamlit: data apps in pure Python.** Turns a script into an interactive dashboard with no front-end code. Best for analysts, internal tools, and data exploration.
- **Gradio: ML demos.** Wraps a function in a shareable UI (text, image, audio inputs) in a few lines. Best for showcasing and testing models.

## Quick decision path

1. Will other programs call it? → **FastAPI** (or Flask for something tiny).
2. Do you need users, a database, an admin panel, and a long-lived product? → **Django**.
3. Is it a data dashboard or internal analysis tool? → **Streamlit**.
4. Do you just need to demo a model to non-technical people? → **Gradio**.
5. Need minimal footprint and full control? → **Flask**.

**Note:** Streamlit and Gradio are *application* tools (UI included, limited customisation, not meant as general REST backends). FastAPI is API-first; this POC also includes a small browser form at `/` alongside its JSON API and generated docs. Flask and Django can do both; Django does it with the most built in.
