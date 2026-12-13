
Unit tests: Simulation
    1. To test if a function works, do a unit test
    2. Check for bounds, data types, (optional) duplicity, etc.

    –> Do so via pytest or the tool for testing. You made need to set up a .venv for downloading this. Refer to README.md of this directory for how to set the .venv up.

Integration tests: Simulation
    1. To test if a set of function works, do an integration test
    2. Check for bounds, data types, (optional) duplicity, etc.

    –> Do so via pytest or the tool for testing. You made need to set up a .venv for downloading this. Refer to README.md of this directory for how to set the .venv up.

System tests: Real-World
    1. Integrate the frontend and backend, such that there is a real-world event source for the input
    2. Make sure that if there is a client and server architecture that you hook up the necessary RQs (tunneling service, HTTP APIs, etc.)



Black-box testing is for checking if the RQs are met or not.
    E.g., 
    (1) missing features, 
    (2) wrong user-visible behavior, 
    (3) unclear or missing rules (is an empty file valid?), 
    (4) misunderstood limits (is exactly 25MB allowed?), 
    (5) poor error messages, 
    (6) problems that only appear when the whole flow is used
    ,etc.

    Used as acceptance (validation) tests tied to numbered requirements, so every requirement has at least one pass/fail test.
    Then, run branch coverage (coverage run --branch -m pytest) to find untested code, then turn each uncovered branch into a test.

White-box testing is for checking if the logic is sound.
    E.g., 
    (1) Conditional branches no test reaches, 
    (2) wrong order of checks, 
    (3) comparison mistakes such as > versus >=, 
    (4) unhandled exceptions, and error or cleanup paths
    ,etc.

    Used as verification tests.
    Then, run branch coverage (coverage run --branch -m pytest) to find untested code, then turn each uncovered branch into a test.



After:
    1. Add a regression test whenever either approach finds a bug, and elaborate and update the requirements to reflect the rules not accounted for before.
    2. Run both kinds in the fast in-memory suite and in the end-to-end suite, so logic bugs are caught early and integration bugs are caught before release.
