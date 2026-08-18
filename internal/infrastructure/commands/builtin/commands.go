package builtin

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// RegisterBuiltinCommands registers all standard Gosling slash commands into the registry.
func RegisterBuiltinCommands(
	reg *command.Registry,
	scanner syscheck.Scanner,
	syscheckPath string,
) {
	reg.MustRegister(&HelpCommand{registry: reg})
	reg.MustRegister(&ClearCommand{})
	reg.MustRegister(&SyscheckCommand{scanner: scanner, reportPath: syscheckPath})
	reg.MustRegister(&RepoMapCommand{baseDir: "."})
	reg.MustRegister(&GrepRepoCommand{baseDir: "."})
	reg.MustRegister(&FindDefCommand{})
	reg.MustRegister(&FindRefCommand{})
	reg.MustRegister(&ExitCommand{})
}

// HelpCommand displays available slash commands.
type HelpCommand struct {
	registry *command.Registry
}

func (c *HelpCommand) Name() string        { return "/help" }
func (c *HelpCommand) Description() string { return "Show available slash commands and usage" }
func (c *HelpCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	execCtx.Output.WriteString("Available Commands:\n")
	for _, cmd := range c.registry.List() {
		execCtx.Output.WriteString(fmt.Sprintf("  %-18s %s\n", cmd.Name(), cmd.Description()))
	}
	return nil
}

// ClearCommand clears the conversation history.
type ClearCommand struct{}

func (c *ClearCommand) Name() string        { return "/clear" }
func (c *ClearCommand) Description() string { return "Clear conversation history" }
func (c *ClearCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	if execCtx.Conversation != nil {
		execCtx.Conversation.Clear(true)
	}
	execCtx.Output.WriteString("Conversation history cleared.")
	return nil
}

// SyscheckCommand runs the system environment scanner.
type SyscheckCommand struct {
	scanner    syscheck.Scanner
	reportPath string
}

func (c *SyscheckCommand) Name() string        { return "/syscheck" }
func (c *SyscheckCommand) Description() string { return "Run host system check and generate environment report" }
func (c *SyscheckCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	categories := infrasyscheck.DefaultCategories()
	report := c.scanner.ScanAll(ctx, categories)

	if c.reportPath != "" {
		_ = fsutil.WriteFile(c.reportPath, report.Markdown())
	}

	installed, total := report.Summary()
	execCtx.Output.WriteString(fmt.Sprintf("System Check: %d/%d tools detected. Report written to %s\n", installed, total, c.reportPath))
	return nil
}

// RepoMapCommand displays a lightweight workspace directory structure.
type RepoMapCommand struct {
	baseDir string
}

func (c *RepoMapCommand) Name() string        { return "/repo_map" }
func (c *RepoMapCommand) Description() string { return "Display repository directory tree" }
func (c *RepoMapCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	var files []string
	err := filepath.Walk(c.baseDir, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return nil
		}
		if info.IsDir() {
			name := info.Name()
			if strings.HasPrefix(name, ".") || name == "vendor" || name == "node_modules" {
				return filepath.SkipDir
			}
			return nil
		}
		rel, _ := filepath.Rel(c.baseDir, path)
		if !strings.HasPrefix(rel, ".") {
			files = append(files, rel)
		}
		return nil
	})

	if err != nil {
		return err
	}

	execCtx.Output.WriteString(fmt.Sprintf("Repository Map (%d files):\n", len(files)))
	limit := 30
	for i, f := range files {
		if i >= limit {
			execCtx.Output.WriteString(fmt.Sprintf("  ... and %d more files\n", len(files)-limit))
			break
		}
		execCtx.Output.WriteString(fmt.Sprintf("  - %s\n", f))
	}
	return nil
}

// GrepRepoCommand performs simple grep search in workspace.
type GrepRepoCommand struct {
	baseDir string
}

func (c *GrepRepoCommand) Name() string        { return "/grep_repo" }
func (c *GrepRepoCommand) Description() string { return "Search for pattern across workspace files: /grep_repo <pattern>" }
func (c *GrepRepoCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	if len(args) == 0 {
		execCtx.Output.WriteString("Usage: /grep_repo <pattern>")
		return nil
	}
	pattern := args[0]
	var matches []string

	_ = filepath.Walk(c.baseDir, func(path string, info os.FileInfo, err error) error {
		if err != nil || info.IsDir() {
			if info != nil && info.IsDir() && (strings.HasPrefix(info.Name(), ".") || info.Name() == "vendor") {
				return filepath.SkipDir
			}
			return nil
		}
		content, err := os.ReadFile(path)
		if err != nil {
			return nil
		}
		if strings.Contains(string(content), pattern) {
			rel, _ := filepath.Rel(c.baseDir, path)
			matches = append(matches, rel)
		}
		return nil
	})

	execCtx.Output.WriteString(fmt.Sprintf("Grep results for '%s' (%d matches):\n", pattern, len(matches)))
	for _, m := range matches {
		execCtx.Output.WriteString(fmt.Sprintf("  - %s\n", m))
	}
	return nil
}

// FindDefCommand placeholder for symbol lookup.
type FindDefCommand struct{}

func (c *FindDefCommand) Name() string        { return "/find_definition" }
func (c *FindDefCommand) Description() string { return "Find symbol definition: /find_definition <symbol>" }
func (c *FindDefCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	if len(args) == 0 {
		execCtx.Output.WriteString("Usage: /find_definition <symbol>")
		return nil
	}
	execCtx.Output.WriteString(fmt.Sprintf("Searching definition for '%s'...", args[0]))
	return nil
}

// FindRefCommand placeholder for reference lookup.
type FindRefCommand struct{}

func (c *FindRefCommand) Name() string        { return "/find_references" }
func (c *FindRefCommand) Description() string { return "Find symbol references: /find_references <symbol>" }
func (c *FindRefCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	if len(args) == 0 {
		execCtx.Output.WriteString("Usage: /find_references <symbol>")
		return nil
	}
	execCtx.Output.WriteString(fmt.Sprintf("Searching references for '%s'...", args[0]))
	return nil
}

// ExitCommand triggers application exit.
type ExitCommand struct{}

func (c *ExitCommand) Name() string        { return "/exit" }
func (c *ExitCommand) Description() string { return "Exit Gosling assistant" }
func (c *ExitCommand) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	if execCtx.Conversation != nil {
		execCtx.Conversation.AddMessage(conversation.Message{
			Role:    conversation.RoleSystem,
			Content: "Exiting session...",
		})
	}
	execCtx.Output.WriteString("Goodbye!")
	return nil
}
