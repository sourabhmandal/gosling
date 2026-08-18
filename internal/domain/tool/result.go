package tool

// Result holds the outcome of a tool execution.
type Result struct {
	Content  string         `json:"content"`
	IsError  bool           `json:"is_error,omitempty"`
	Metadata map[string]any `json:"metadata,omitempty"`
}

// SuccessResult creates a successful tool result.
func SuccessResult(content string) *Result {
	return &Result{
		Content: content,
		IsError: false,
	}
}

// ErrorResult creates an error tool result.
func ErrorResult(content string) *Result {
	return &Result{
		Content: content,
		IsError: true,
	}
}
