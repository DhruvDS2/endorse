# intake/

Email + attachments → `ChangeRequest` (`contracts/change_request.py`) with a confidence per field. Calls the model through `agent/models.py`'s interface (stub it until that exists). Never reads `data/truth/`.
