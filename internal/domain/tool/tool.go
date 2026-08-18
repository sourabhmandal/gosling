package tool

import (
	"context"
)

// Tool is the domain interface that every Gosling tool must implement.
type Tool interface {
	// Name returns the unique identifier for the tool (e.g. "syscheck", "read_file").
	Name() string
	// Description provides a human and LLM-readable summary of what the tool does.
	Description() string
	// Parameters returns the JSON Schema defining expected arguments.
	Parameters() map[string]any
	// Execute performs the tool's action with the given JSON/unmarshaled arguments.
	Execute(ctx context.Context, arguments string) (*Result, error)
}
