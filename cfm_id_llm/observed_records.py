"""Measurement scope, independent of population numbers and causal approval."""
from pydantic import Field
from .population_ate_reading import Strict


class SampleObservation(Strict):
    complete_assignment_recorded: bool | None
    outcomes_with_assignment: bool | None
    complete_outcome_recording: bool | None = Field(description='All listed outcome_nodes have their defined outcome recorded in this study; not selectively observed by treatment or outcome. Unknown/false does not authorize full observation-law identification.')
    treatment_matches_definition: bool | None = Field(default=None,
        description='Whether the recorded treatment coding is known to match the treatment in the question. If records say A/B but which is new/old is unknown, use null; do not guess a mapping from requested 0/1 target arms.')
