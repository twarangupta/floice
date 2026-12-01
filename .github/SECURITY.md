# Security

If you find a security problem in Floice, please report it privately instead of opening a public issue:

https://github.com/twarangupta/floice/security/advisories/new

Please include what you found, how to reproduce it, and which version you used. You should get a reply within a week.

Good to know when reporting:

- Floice stores the Groq API key in plain text in %APPDATA%\Floice\config.json on the user's PC. This is by design for now.
- Audio is sent only to Groq and is never written to disk.
- Never include a real API key in a report.
