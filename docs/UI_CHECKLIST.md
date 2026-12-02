# UI acceptance checklist

Run this checklist against the gateway and UI containers after the required M2–M13 services are available. Record the run id and observed result beside the manual step; do not mark a step complete from a mocked response.

| Requirement | Component / manual step | Expected observation |
| --- | --- | --- |
| U1 | Sign up, log out, log in, save profile; refresh and read profile. | Account can log in; saved profile is returned. |
| U2 | Submit a niche wish in Discover. | Ranked ideas with verdict and short reason appear. |
| U3 | Start a workflow and watch Live agent view. | Agent, tool events, and spend update during the run. |
| U4 | Trigger a configured expensive search. | Stated cost appears and the run waits for approval or decline. |
| U5 | Submit an idea with missing material details. | Only result-changing clarifying questions are requested and can be answered. |
| U6 | Open a completed verdict card. | Verdict, gates, six scores with evidence links, weights, confidence, and stability are shown. |
| U7 | Open “what would make this GO” and apply a change. | M11 computes and returns version 2. |
| U8 | Challenge a claim on the verdict card. | Critic returns supported/unsupported status for that claim. |
| U9 | Open history, select two ideas, compare. | Versions/history and all six dimensions for both ideas are visible. |
| U10 | Open an insufficient-evidence result. | View states which evidence is missing and does not invent a reason. |

Current implementation status: gateway sign-up/login/profile and API page wiring are implemented. Several workflow UI states are wired to API responses but cannot complete until the upstream services listed in `docs/HANDOFF.md` exist. The current UI renders returned verdict/evidence JSON as a simple card; six-dimension evidence links and claim-level Challenge buttons need the final M11 response contract to be available.
