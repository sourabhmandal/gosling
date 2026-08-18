package builtin

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"os/exec"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

// ExecCommandTool allows execution of terminal and CLI commands.
type ExecCommandTool struct {
	workDir string
	timeout time.Duration
}

// NewExecCommandTool creates a new ExecCommandTool instance.
func NewExecCommandTool(workDir string, timeout time.Duration) *ExecCommandTool {
	if timeout <= 0 {
		timeout = 30 * time.Second
	}
	return &ExecCommandTool{
		workDir: workDir,
		timeout: timeout,
	}
}

func (t *ExecCommandTool) Name() string {
	return "exec_command"
}

func (t *ExecCommandTool) Description() string {
	return "Executes a shell command (e.g. git, dbt, duckdb, kafka-topics, go test, etc.) and returns combined stdout/stderr."
}

func (t *ExecCommandTool) Parameters() map[string]any {
	return map[string]any{
		"type": "object",
		"properties": map[string]any{
			"command": map[string]any{
				"type":        "string",
				"description": "Shell command line to execute.",
			},
		},
		"required": []string{"command"},
	}
}

type execCommandArgs struct {
	Command string `json:"command"`
}

func (t *ExecCommandTool) Execute(ctx context.Context, arguments string) (*tool.Result, error) {
	var args execCommandArgs
	if err := json.Unmarshal([]byte(arguments), &args); err != nil {
		return tool.ErrorResult(fmt.Sprintf("invalid arguments JSON: %v", err)), nil
	}

	if args.Command == "" {
		return tool.ErrorResult("command parameter cannot be empty"), nil
	}

	cmdCtx, cancel := context.WithTimeout(ctx, t.timeout)
	defer cancel()

	cmd := exec.CommandContext(cmdCtx, "sh", "-c", args.Command)
	if t.workDir != "" {
		cmd.Dir = t.workDir
	}

	var combinedBuf bytes.Buffer
	cmd.Stdout = &combinedBuf
	cmd.Stderr = &combinedBuf

	err := cmd.Run()
	output := combinedBuf.String()

	if err != nil {
		return tool.ErrorResult(fmt.Sprintf("command failed: %v\nOutput:\n%s", err, output)), nil
	}

	if output == "" {
		output = "(command executed with no output)"
	}

	return tool.SuccessResult(output), nil
}
