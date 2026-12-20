"""Local LLM wrapper (Qwen2.5-Instruct, optionally 4-bit)."""

from __future__ import annotations


class HFChatGenerator:
    """Greedy (deterministic) chat generation with a Hugging Face causal LM."""

    def __init__(self, model_name: str, load_in_4bit: bool = True, max_new_tokens: int = 384):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.max_new_tokens = max_new_tokens
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)

        kwargs: dict = {"device_map": "auto"}
        if torch.cuda.is_available():
            compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            if load_in_4bit:
                from transformers import BitsAndBytesConfig

                # NF4: a 4-bit format that suits how model weights are spread.
                # Matrix multiplications still run in compute_dtype.
                kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=compute_dtype,
                    bnb_4bit_use_double_quant=True,
                )
            else:
                kwargs["dtype"] = compute_dtype
        else:
            kwargs["dtype"] = torch.float32  # CPU fallback: works, but slow

        self.model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        self.model.eval()

    def generate(self, messages: list[dict[str, str]]) -> str:
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        with self.torch.inference_mode():
            output = self.model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,  # greedy: same input, same answer
                temperature=None,
                top_p=None,
                top_k=None,
            )
        new_tokens = output[0, inputs["input_ids"].shape[1] :]  # drop the echoed prompt
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
