"""Entry point for the free Hugging Face Space (ZeroGPU hardware).

ZeroGPU only starts apps that Gradio launches and that declare a GPU function.
So Gradio launches and owns the web server, and the DocuMind FastAPI app (API
plus React site) is placed in front of it. Answers come from a hosted model
(Groq), search models run on the CPU, and the GPU is never used.

Space secret needed: GROQ_API_KEY.
"""

import os

# Settings for the Space. Real environment variables (Space settings) still win.
os.environ.setdefault("RAG_LLM_API_KEY", os.environ.get("GROQ_API_KEY", ""))
os.environ.setdefault("RAG_LLM_PROVIDER", "api")
os.environ.setdefault("RAG_DEVICE", "cpu")
os.environ.setdefault("RAG_FRAME_ANCESTORS", '["https://huggingface.co"]')
os.environ.setdefault("OMP_NUM_THREADS", "4")  # the machine shows 192 cores but we only get a share

import spaces  # noqa: E402  (must come before anything that loads torch)
import gradio as gr  # noqa: E402
from starlette.routing import Mount  # noqa: E402

from app.main import create_app, start_background_work  # noqa: E402


@spaces.GPU
def zerogpu_placeholder() -> str:
    """ZeroGPU won't start without a GPU function. This one is never called."""
    return "unused"


api = create_app()
start_background_work(api.state.ctx)

with gr.Blocks(title="DocuMind AI") as demo:
    gr.Markdown("DocuMind AI is starting…")

# ssr_mode=False: no Node.js proxy in front, so Python receives every request.
server_app, _, _ = demo.launch(prevent_thread_lock=True, ssr_mode=False)
# Put DocuMind in front of Gradio's routes, so every page is served by our app.
server_app.router.routes.insert(0, Mount("", app=api))
demo.block_thread()
