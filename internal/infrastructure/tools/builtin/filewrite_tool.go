package builtin

import (
	"context"
	"encoding/json"
	"fmt"
	"path/filepath"

	"github.com/sambhavlabs/gosling/internal/domain/tool"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// WriteFileTool writes or creates files in the filesystem.
type WriteFileTool struct {
	baseDir string
}

// NewWriteFileTool creates a new WriteFileTool instance.
func NewWriteFileTool(baseDir string) *WriteFileTool {
	if baseDir == "" {
		baseDir = "."
	}
	return &WriteFileTool{baseDir: baseDir}
}

func (t *WriteFileTool) Name() string {
	return "write_file"
}

func (t *WriteFileTool) Description() string {
	return "Writes content to a file at the specified path, creating directories if needed."
}

func (t *WriteFileTool) Parameters() map[string]any {
	return map[string]any{
		"type": "object",
		"properties": map[string]any{
			"path": map[string]any{
				"type":        "string",
				"description": "Path to the file to create or overwrite.",
			},
			"content": map[string]any{
				"type":        "string",
				"description": "Full text content to write into the file.",
			},
		},
		"required": []string{"path", "content"},
	}
}

type writeFileArgs struct {
	Path    string `json:"path"`
	Content string `json:"content"`
}

func (t *WriteFileTool) Execute(ctx context.Context, arguments string) (*tool.Result, error) {
	var args writeFileArgs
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

	if err := fsutil.WriteFile(fullPath, args.Content); err != nil {
		return tool.ErrorResult(fmt.Sprintf("failed to write file '%s': %v", args.Path, err)), nil
	}

	return tool.SuccessResult(fmt.Sprintf("Successfully wrote %d bytes to %s", len(args.Content), args.Path)), nil
}
