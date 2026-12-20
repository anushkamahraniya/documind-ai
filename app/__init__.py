import os

# Turn off Transformers' "hub kernels": they download and run code at load time,
# and need Triton, which Windows doesn't have.
os.environ.setdefault("USE_HUB_KERNELS", "NO")
