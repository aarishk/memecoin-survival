# Model provenance · verified October website study

These are the planned pinned weights, not evidence that full predictions have run. Dates below
are the publication times of the exact Hugging Face revisions. Where a corpus cutoff is not
stated, the published revision still predates the October 2024 website collection.

| Component | Published revision (UTC) | Corpus timing |
|---|---|---|
| [ProsusAI FinBERT](https://huggingface.co/ProsusAI/finbert/tree/4556d13015211d73dccd3fdd39d39232506f3e43) | May 23, 2023 | Pretrained financial-sentiment model described in 2019; exact corpus cutoff not stated. The project's binary head is trained separately, on training coins only. |
| [FinGPT multitask LoRA](https://huggingface.co/FinGPT/fingpt-mt_llama2-7b_lora/tree/0e3fe7fc386a4c3ae2b45f36885c58d928f97300) | November 7, 2023 | Exact adapter training cutoff not stated. Zero-shot for our prediction task. |
| [Llama-2-7B base mirror](https://huggingface.co/NousResearch/Llama-2-7b-hf/tree/8efe6c9b93655b934e27bd9981e3ec13e55aee9d) | June 3, 2024 | Llama 2 pretraining cutoff reported as September 2022. Use the base weights with the FinGPT LoRA, not the chat checkpoint. |
| [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/bb46c15ee4bb56c5b63245ef50fd7637234d6f75) | September 25, 2024 | Exact training cutoff not stated in the pinned model card. |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/ea78891063587eb050ed4166b20062eaf978037c) | October 10, 2024 | The model card describes sources and pretraining; use only the training-website corpus as the retrieval index. |

Both 7B models passed the local Apple Silicon smoke test using the same MLX 4-bit affine
quantization setup. This is a runtime check on synthetic input, not prediction quality. In the
optional Colab fallback, both would use the same CUDA/NF4 setup; do not mix backends in a comparison.
