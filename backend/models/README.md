Local embedding models should be placed here.

Recommended path for the built-in BGE configuration:

- `backend/models/bge-base-zh-v1.5/`

The directory should contain the Hugging Face model files, for example:

- `config.json`
- `tokenizer.json` or tokenizer vocab files
- `model.safetensors` or `pytorch_model.bin`
- any special token/config files shipped with the model

If you want to place the model elsewhere, set one of the following:

- environment variable: `LOCAL_EMBEDDING_MODEL_ROOT=/your/model/root`
- pipeline config override: `embedding.parameters.model_path`
