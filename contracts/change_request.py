"""C4 · ChangeRequest: what intake produces and the agent consumes. Frozen."""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field


class AddressChange(BaseModel):
    type: Literal["address"]
    street: str
    city: str
    state: str
    zip: str


class AddDriver(BaseModel):
    type: Literal["add_driver"]
    first: str
    last: str
    suffix: str = ""
    dob: str
    license_no: str
    license_state: str
    relation: Literal["self", "spouse", "child", "other"]


class RemoveDriver(BaseModel):
    type: Literal["remove_driver"]
    first: str
    last: str
    reason: str = ""


class ReplaceVehicle(BaseModel):
    type: Literal["replace_vehicle"]
    old_vin: str
    old_year: int | None = None
    old_make: str = ""
    old_model: str = ""
    new_vin: str
    year: int
    make: str
    model: str
    has_lienholder: bool = False


class MailingAddress(BaseModel):
    """Non-rating: changes where mail goes, not where the car is garaged."""
    type: Literal["mailing_address"]
    street: str
    city: str
    state: str
    zip: str


class NameCorrection(BaseModel):
    """Non-rating: fixes a driver's name on the policy (e.g. a missing "Sr.")."""
    type: Literal["name_correction"]
    driver_first: str
    driver_last: str
    new_first: str
    new_last: str
    new_suffix: str = ""


Change = Annotated[
    Union[AddressChange, AddDriver, RemoveDriver, ReplaceVehicle, MailingAddress, NameCorrection],
    Field(discriminator="type"),
]


class ChangeRequest(BaseModel):
    case_id: str
    policy_id: str
    requester_email: str
    effective_date: str
    changes: list[Change]
    confidence: dict[str, float] = {}   # "changes.1.license_no" -> 0.62
    missing: list[str] = []             # field paths intake couldn't find
    notes: str = ""
    approval_code: str = ""             # underwriter code for a backdated change, e.g. "UW-48213"
    documents: dict[str, str] = {}      # document type -> attachment path, e.g. {"bill_of_sale": ".../bill_of_sale_honda.png"}
