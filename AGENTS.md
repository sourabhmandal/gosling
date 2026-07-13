| JS Package | Version | Used In | Purpose | Go Alternative |
|------------|---------|---------|---------|----------------|
| @anthropic-ai/sdk | 0.91.1 | pi-ai | Anthropic Claude API client | `github.com/anthropics/anthropic-sdk-go` (official) |
| openai | 6.26.0 | pi-ai | OpenAI API client | `github.com/openai/openai-go` (official) |
| @google/genai | 1.52.0 | pi-ai | Google Gemini API client | `github.com/google/generative-ai-go` (official) |
| @mistralai/mistralai | 2.2.6 | pi-ai | Mistral AI API client | `github.com/mistralai/mistralai-go` (official) |
| @aws-sdk/client-bedrock-runtime | 3.1048.0 | pi-ai | AWS Bedrock inference runtime | `github.com/aws/aws-sdk-go-v2/service/bedrockruntime` (official) |
| undici | 8.5.0 | coding-agent | HTTP client with streaming/keep-alive | `net/http` (stdlib) — no third-party needed |
| http-proxy-agent | 7.0.2 | pi-ai | HTTP proxy support for outgoing requests | `net/http.Transport.Proxy` + `http.ProxyFromEnvironment` (stdlib) |
| https-proxy-agent | 7.0.6 | pi-ai | HTTPS proxy support (CONNECT tunneling) | `net/http.Transport.Proxy` (stdlib) |
| diff | 8.0.4 | coding-agent | Myers diff algorithm, unified patches | `github.com/sergi/go-diff` or `github.com/hexops/gotextdiff` |
| highlight.js | 10.7.3 | coding-agent | Syntax highlighting | `github.com/alecthomas/chroma/v2` |
| marked | 18.0.5 | pi-tui | Markdown parser and renderer | `github.com/yuin/goldmark` |
| get-east-asian-width | 1.6.0 | pi-tui | Determine East Asian Width (EAW) of Unicode characters for terminal layout | `github.com/mattn/go-runewidth` |
| partial-json | 0.1.7 | pi-ai | Parse incomplete JSON from LLM streaming output | No stable equivalent; implement using `encoding/json.Decoder` with error recovery |
| typebox | 1.1.38 | pi-ai, agent, coding-agent | Runtime JSON Schema validation + TypeScript types | Struct tags + `encoding/json`; runtime validation: `github.com/santhosh-tekuri/jsonschema` |
| yaml | 2.9.0 | agent, coding-agent | YAML parsing and serialization | `gopkg.in/yaml.v3` |
| cross-spawn | 7.0.6 | coding-agent | Cross-platform child process spawning | `os/exec` (stdlib) |
| proper-lockfile | 4.1.2 | coding-agent | Inter-process file locking | `github.com/gofrs/flock` |
| @mariozechner/clipboard | 0.3.9 | coding-agent | System clipboard access | `github.com/atotto/clipboard` |
| glob | 13.0.6 | coding-agent | Filesystem glob matching | `path/filepath.Glob` (stdlib); recursive: `github.com/bmatcuk/doublestar/v4` |
| minimatch | 10.2.5 | coding-agent | Glob pattern matching against paths | `github.com/gobwas/glob` |
| ignore | 7.0.5 | agent, coding-agent | `.gitignore`-style pattern matching | `github.com/sabhiram/go-gitignore` |
| chalk | 5.6.2 | coding-agent | Terminal string styling (colors, bold, etc.) | `github.com/charmbracelet/lipgloss` or `github.com/fatih/color` |
| semver | 7.8.0 | coding-agent | Semantic version parsing and comparison | `github.com/Masterminds/semver/v3` or `golang.org/x/mod/semver` |
| hosted-git-info | 9.0.3 | coding-agent | Parse Git hosting metadata from URLs | No direct equivalent; use `net/url` with manual parsing |
| @opentelemetry/api | 1.9.0 | pi-ai | OpenTelemetry tracing API | `go.opentelemetry.io/otel` (official) |
| @silvia-odwyer/photon-node | 0.3.4 | coding-agent | Image processing (WASM/native bindings) | `github.com/disintegration/imaging` (pure Go) or `github.com/h2non/bimg` (libvips) |