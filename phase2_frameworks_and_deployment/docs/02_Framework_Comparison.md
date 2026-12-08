# Framework Comparison: FastAPI vs Flask vs Django vs Streamlit vs Gradio

All five POCs in this project implement the **same feature** (a text analyzer returning word count and simple sentiment), which makes the comparison direct.

| Criteria | **FastAPI** | **Flask** | **Django** | **Streamlit** | **Gradio** |
|---|---|---|---|---|---|
| **Primary purpose** | High-performance APIs | Lightweight web apps/APIs | Full-stack web framework | Data apps & dashboards | ML model demos |
| **Type** | API | API + web (micro-framework) | API + web (full-stack) | Application (UI) | Application (UI) |
| **Language** | Python | Python | Python | Python | Python |
| **Learning curve** | Low–medium (type hints, async) | Low | Medium–high | Very low | Very low |
| **Typical setup size (this POC)** | ~20 lines, 1 file | ~35 lines, 1 file | ~7 files (project + app) | ~15 lines, 1 file | ~20 lines, 1 file |
| **Built-in UI** | Small form at `/` plus Swagger docs | Templates (Jinja2) | Templates + admin panel | Yes, widgets in Python | Yes, auto-generated from function signature |
| **Auto API docs** | Yes (OpenAPI/Swagger, ReDoc) | No (needs extensions) | No (needs DRF + extras) | No | Auto API page (`/?view=api`) |
| **Data validation** | Built-in (Pydantic) | Manual / extensions | Forms / serializers | Widget-level | Component-level |
| **Database / ORM** | None built-in (use SQLAlchemy etc.) | None built-in | Built-in ORM + migrations | None (use any library) | None |
| **Auth / admin** | Manual / libraries | Extensions | Built-in | Basic / external | Basic auth option |
| **Async support** | Native | Limited (since 2.0) | Partial (ASGI) | n/a (script rerun model) | Queue-based |
| **Performance** | Very high | Moderate | Moderate | Moderate (reruns script on interaction) | Moderate |
| **Customisation** | High | Very high | High (within conventions) | Limited | Limited |
| **Production server** | Uvicorn | Gunicorn | Gunicorn | Built-in Streamlit server | Built-in server |
| **Docker port (POC)** | 8000 | 5000 | 8001 | 8501 | 7860 |
| **Best for** | ML serving, microservices | Small services, prototypes | Large data-driven products | Dashboards, internal tools | Model demos, quick sharing |
| **Weakness** | No UI; smaller ecosystem than Django | Lots of manual assembly as app grows | Heavy for small tasks | Not for REST APIs; limited layout control | Not for complex multi-page products |
| **Maturity** | Newer (2018), fast-growing | Mature (2010) | Very mature (2005) | Mature (2019) | Mature (2019) |

## Summary recommendations

- **Building a backend that other software consumes:** FastAPI.
- **Small, simple service or custom stack:** Flask.
- **Full product with users, data, and admin:** Django.
- **Fast data dashboard:** Streamlit.
- **Quick ML demo to share:** Gradio.

## Observations from building the POCs

- Gradio and Streamlit produced a working UI in the fewest lines, but gave no REST-style endpoints for other services to call.
- FastAPI gives validation (blank `text` returns HTTP 422), a browser form, and interactive docs. Flask and Django provide browser forms and use manual API checks (HTTP 400).
- Django needed the most files and configuration, but offers the most (ORM, admin, auth) once the project grows.
- Flask sits between the two: one file like FastAPI, but validation and docs are your responsibility.
