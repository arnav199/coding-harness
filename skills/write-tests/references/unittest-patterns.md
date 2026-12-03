# Python `unittest` Patterns

- Use `tempfile.TemporaryDirectory()` for isolated filesystem fixtures.
- Test both return values and side effects (created files, exit codes, error strings).
- Use `unittest.mock.patch` to isolate external network or environment boundaries when testing pure logic.
