# src/train_sft_lora.py   (trl >= 0.19 pour le format prompt/completion ; GPU T4 de Colab suffisant)
from datasets import load_dataset
from peft import LoraConfig
from trl import SFTTrainer, SFTConfig
ds = load_dataset("json", data_files="data/sft_humaid.jsonl")["train"].train_test_split(0.05, seed=0)
SFTTrainer(model="Qwen/Qwen2.5-1.5B-Instruct", train_dataset=ds["train"], eval_dataset=ds["test"],
    args=SFTConfig(output_dir="models/sft_lora", per_device_train_batch_size=8, gradient_accumulation_steps=2,
                   num_train_epochs=1, learning_rate=2e-4, max_length=192, fp16=True, logging_steps=50, report_to="none"),
    peft_config=LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, task_type="CAUSAL_LM",
                           target_modules=["q_proj", "v_proj"])).train()