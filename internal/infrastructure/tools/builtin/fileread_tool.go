package builtin

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"

	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

// ReadFileTool reads files from the local filesystem.
type ReadFileTool struct {
	baseDir string
}

// NewReadFileTool creates a new ReadFileTool instance.
func NewReadFileTool(baseDir string) *ReadFileTool {
	if baseDir == "" {
		baseDir = "."
	}
	return &ReadFileTool{baseDir: baseDir}
}

func (t *ReadFileTool) Name() string {
	return "read_file"
}

func (t *ReadFileTool) Description() string {
	return "Reads the complete contents of a file at the specified path."
}

func (t *ReadFileTool) Parameters() map[string]any {
	return map[string]any{
		"type": "object",
		"properties": map[string]any{
			"path": map[string]any{
				"type":        "string",
				"description": "Relative or absolute path to the file to read.",
			},
		},
		"required": []string{"path"},
	}
}

type readFileArgs struct {
	Path string `json:"path"`
}

func (t *ReadFileTool) Execute(ctx context.Context, arguments string) (*tool.Result, error) {
	var args readFileArgs
	if err := json.Unmarshal([]byte(arguments), &args); err != nil {
		return tool.ErrorResult(fmt.Sprintf("invalid arguments JSON: %v", err)), nil
	}

	if args.Path == "" {
		return tool.ErrorResult("path parameter cannot be empty"), nil
	}

	fullPath := args.Path
	if !filepath.IsAbs(fullPath) {
		fullPath = filepath.Join(t.baseDir, fullPath)
	}

	content, err := os.ReadFile(fullPath)
	if err != nil {
		return tool.ErrorResult(fmt.Sprintf("failed to read file '%s': %v", args.Path, err)), nil
	}

	return tool.SuccessResult(string(content)), nil
}
