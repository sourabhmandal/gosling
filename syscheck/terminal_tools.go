package syscheck

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"runtime"
	"sort"
	"strings"
	"time"

	"github.com/sambhavlabs/goose/utils"
)

// Tool describes a single binary we want to detect on the system.
type Tool struct {
	Name        string   // Display name
	Command     string   // Binary name to look up in PATH
	VersionArgs []string // Args to pass to get version info, e.g. []string{"--version"}
}

// CheckResult holds the outcome of probing a single Tool.
type CheckResult struct {
	Tool      Tool
	Installed bool
	Path      string
	Version   string
	Error     string
}

// Category groups tools under a heading for the report (e.g. "Languages", "Terminal Tools").
type Category struct {
	Title string
	Tools []Tool
}

func SystemToolsScan(outPath string) {
	categories := buildCategories()

	var results []struct {
		Category string
		Result   CheckResult
	}

	for _, cat := range categories {
		for _, t := range cat.Tools {
			r := checkTool(t)
			results = append(results, struct {
				Category string
				Result   CheckResult
			}{Category: cat.Title, Result: r})
		}
	}

	md := renderMarkdown(categories, results)

	if err := utils.EnsureDir(outPath); err != nil {
		fmt.Fprintf(os.Stderr, "failed to create output directory: %v\n", err)
		os.Exit(1)
	}

	if err := os.WriteFile(outPath, []byte(md), 0644); err != nil {
		fmt.Fprintf(os.Stderr, "failed to write report: %v\n", err)
		os.Exit(1)
	}

	fmt.Printf("System check complete. Report written to %s\n", outPath)
}

// buildCategories defines everything we want to check. Extend these
// slices to add more languages or tools.
func buildCategories() []Category {
	return []Category{
		{
			Title: "Programming Languages & Runtimes",
			Tools: []Tool{
				{"Go", "go", []string{"version"}},
				{"Python 3", "python3", []string{"--version"}},
				{"Python", "python", []string{"--version"}},
				{"Node.js", "node", []string{"--version"}},
				{"npm", "npm", []string{"--version"}},
				{"Java", "java", []string{"-version"}},
				{"Rust (rustc)", "rustc", []string{"--version"}},
				{"Cargo", "cargo", []string{"--version"}},
				{"Ruby", "ruby", []string{"--version"}},
				{"PHP", "php", []string{"--version"}},
				{"Perl", "perl", []string{"--version"}},
				{".NET", "dotnet", []string{"--version"}},
				{"GCC", "gcc", []string{"--version"}},
				{"G++", "g++", []string{"--version"}},
				{"Clang", "clang", []string{"--version"}},
				{"TypeScript (tsc)", "tsc", []string{"--version"}},
				{"Deno", "deno", []string{"--version"}},
				{"Swift", "swift", []string{"--version"}},
				{"Kotlin", "kotlinc", []string{"-version"}},
			},
		},
		{
			Title: "Version Control",
			Tools: []Tool{
				{"Git", "git", []string{"--version"}},
				{"SVN", "svn", []string{"--version"}},
				{"Mercurial", "hg", []string{"--version"}},
			},
		},
		{
			Title: "Terminal / CLI Utilities",
			Tools: []Tool{
				{"grep", "grep", []string{"--version"}},
				{"sed", "sed", []string{"--version"}},
				{"awk", "awk", []string{"--version"}},
				{"find", "find", []string{"--version"}},
				{"curl", "curl", []string{"--version"}},
				{"wget", "wget", []string{"--version"}},
				{"jq", "jq", []string{"--version"}},
				{"tar", "tar", []string{"--version"}},
				{"make", "make", []string{"--version"}},
				{"cmake", "cmake", []string{"--version"}},
				{"ripgrep (rg)", "rg", []string{"--version"}},
				{"fzf", "fzf", []string{"--version"}},
				{"tmux", "tmux", []string{"-V"}},
				{"vim", "vim", []string{"--version"}},
				{"ssh", "ssh", []string{"-V"}},
				{"rsync", "rsync", []string{"--version"}},
			},
		},
		{
			Title: "Containers & Cloud",
			Tools: []Tool{
				{"Docker", "docker", []string{"--version"}},
				{"Docker Compose", "docker-compose", []string{"--version"}},
				{"Kubernetes CLI", "kubectl", []string{"version", "--client"}},
				{"Terraform", "terraform", []string{"--version"}},
				{"AWS CLI", "aws", []string{"--version"}},
				{"gcloud", "gcloud", []string{"--version"}},
				{"Azure CLI", "az", []string{"--version"}},
			},
		},
		{
			Title: "Package Managers",
			Tools: []Tool{
				{"pip", "pip", []string{"--version"}},
				{"pip3", "pip3", []string{"--version"}},
				{"yarn", "yarn", []string{"--version"}},
				{"pnpm", "pnpm", []string{"--version"}},
				{"apt", "apt", []string{"--version"}},
				{"brew", "brew", []string{"--version"}},
			},
		},
	}
}

// checkTool looks up a binary in PATH and, if found, attempts to run
// it with version flags to extract a human readable version string.
func checkTool(t Tool) CheckResult {
	res := CheckResult{Tool: t}

	path, err := exec.LookPath(t.Command)
	if err != nil {
		res.Installed = false
		res.Error = "not found in PATH"
		return res
	}

	res.Installed = true
	res.Path = path

	version, err := runVersionCommand(t.Command, t.VersionArgs)
	if err != nil {
		res.Version = "unknown"
		res.Error = fmt.Sprintf("found but version check failed: %v", err)
		return res
	}

	res.Version = version
	return res
}

// runVersionCommand executes the binary with the given args and returns
// the first non-empty line of combined stdout+stderr output (many tools,
// e.g. `java -version`, print version info to stderr).
func runVersionCommand(command string, args []string) (string, error) {
	ctxTimeout := 5 * time.Second
	cmd := exec.Command(command, args...)

	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr

	done := make(chan error, 1)
	if err := cmd.Start(); err != nil {
		return "", err
	}
	go func() { done <- cmd.Wait() }()

	select {
	case <-time.After(ctxTimeout):
		_ = cmd.Process.Kill()
		return "", fmt.Errorf("timed out")
	case err := <-done:
		combined := stdout.String() + stderr.String()
		line := firstNonEmptyLine(combined)
		if line == "" {
			if err != nil {
				return "", err
			}
			return "", fmt.Errorf("no output")
		}
		return line, nil
	}
}

func firstNonEmptyLine(s string) string {
	for _, line := range strings.Split(s, "\n") {
		trimmed := strings.TrimSpace(line)
		if trimmed != "" {
			return trimmed
		}
	}
	return ""
}

// renderMarkdown builds the final report content.
func renderMarkdown(categories []Category, results []struct {
	Category string
	Result   CheckResult
}) string {
	var b strings.Builder

	b.WriteString("# System Environment Check\n\n")
	b.WriteString(fmt.Sprintf("- **Generated:** %s\n", time.Now().Format(time.RFC1123)))
	b.WriteString(fmt.Sprintf("- **OS/Arch:** %s/%s\n", runtime.GOOS, runtime.GOARCH))
	b.WriteString(fmt.Sprintf("- **Go Version (runtime):** %s\n\n", runtime.Version()))

	// Summary counts
	installedCount, totalCount := 0, 0
	for _, r := range results {
		totalCount++
		if r.Result.Installed {
			installedCount++
		}
	}
	b.WriteString(fmt.Sprintf("**Summary:** %d/%d tools detected\n\n", installedCount, totalCount))
	b.WriteString("---\n\n")

	// Group results back by category, preserving category order.
	byCategory := make(map[string][]CheckResult)
	for _, r := range results {
		byCategory[r.Category] = append(byCategory[r.Category], r.Result)
	}

	for _, cat := range categories {
		b.WriteString(fmt.Sprintf("## %s\n\n", cat.Title))
		b.WriteString("| Tool | Status | Version | Path |\n")
		b.WriteString("|------|--------|---------|------|\n")

		rows := byCategory[cat.Title]
		sort.Slice(rows, func(i, j int) bool {
			return rows[i].Tool.Name < rows[j].Tool.Name
		})

		for _, r := range rows {
			status := "❌ Not Found"
			version := "-"
			path := "-"

			if r.Installed {
				status = "✅ Installed"
				path = r.Path
				if r.Version != "" {
					version = escapePipe(r.Version)
				} else {
					version = "unknown"
				}
			}

			b.WriteString(fmt.Sprintf("| %s | %s | %s | `%s` |\n",
				r.Tool.Name, status, version, path))
		}
		b.WriteString("\n")
	}

	return b.String()
}

func escapePipe(s string) string {
	return strings.ReplaceAll(s, "|", "\\|")
}
