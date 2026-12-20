"""Local chat model (Qwen2.5-Instruct by default), optionally in 4-bit."""

from __future__ import annotations

import threading


class ChatLLM:
    def __init__(self, model_name: str, load_in_4bit: bool = True, max_new_tokens: int = 512):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.quantized = False

        kwargs: dict = {}
        if torch.cuda.is_available():
            kwargs["device_map"] = "cuda"
            compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            if load_in_4bit:
                from transformers import BitsAndBytesConfig

                # 4-bit weights: a 3B model needs ~2.5 GB of VRAM instead of ~6.5 GB.
                kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=compute_dtype,
                    bnb_4bit_use_double_quant=True,
                )
                self.quantized = True
            else:
                kwargs["dtype"] = compute_dtype
        else:
            kwargs["dtype"] = torch.float32  # CPU: works, but slowly

        self.model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        self.model.eval()
        self.device = str(self.model.device)
        self._lock = threading.Lock()  # one generation at a time on the GPU

    def count_tokens(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    def generate(self, messages: list[dict[str, str]], max_new_tokens: int | None = None) -> str:
        prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        with self._lock, self.torch.inference_mode():
            output = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens or self.max_new_tokens,
                do_sample=False,  # greedy: same input, same answer
                temperature=None,
                top_p=None,
                top_k=None,
                # No repetition_penalty: it also penalises words from the sources, so the model
                # stops copying exact numbers and dates ("at least 5 working days" became
                # "at least").
                pad_token_id=self.tokenizer.eos_token_id,
            )
        new_tokens = output[0, inputs["input_ids"].shape[1] :]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
