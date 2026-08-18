package syscheck

import (
	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
)

// DefaultCategories returns the standard suite of tools to probe across categories.
func DefaultCategories() []syscheck.Category {
	return []syscheck.Category{
		{
			Title: "Programming Languages & Runtimes",
			Tools: []syscheck.ToolSpec{
				{Name: "Go", Command: "go", VersionArgs: []string{"version"}},
				{Name: "Python 3", Command: "python3", VersionArgs: []string{"--version"}},
				{Name: "Python", Command: "python", VersionArgs: []string{"--version"}},
				{Name: "Node.js", Command: "node", VersionArgs: []string{"--version"}},
				{Name: "npm", Command: "npm", VersionArgs: []string{"--version"}},
				{Name: "Java", Command: "java", VersionArgs: []string{"-version"}},
				{Name: "Rust (rustc)", Command: "rustc", VersionArgs: []string{"--version"}},
				{Name: "Cargo", Command: "cargo", VersionArgs: []string{"--version"}},
				{Name: "Ruby", Command: "ruby", VersionArgs: []string{"--version"}},
				{Name: "PHP", Command: "php", VersionArgs: []string{"--version"}},
				{Name: "Perl", Command: "perl", VersionArgs: []string{"--version"}},
				{Name: ".NET", Command: "dotnet", VersionArgs: []string{"--version"}},
				{Name: "GCC", Command: "gcc", VersionArgs: []string{"--version"}},
				{Name: "G++", Command: "g++", VersionArgs: []string{"--version"}},
				{Name: "Clang", Command: "clang", VersionArgs: []string{"--version"}},
				{Name: "TypeScript (tsc)", Command: "tsc", VersionArgs: []string{"--version"}},
				{Name: "Deno", Command: "deno", VersionArgs: []string{"--version"}},
				{Name: "Swift", Command: "swift", VersionArgs: []string{"--version"}},
				{Name: "Kotlin", Command: "kotlinc", VersionArgs: []string{"-version"}},
			},
		},
		{
			Title: "Version Control",
			Tools: []syscheck.ToolSpec{
				{Name: "Git", Command: "git", VersionArgs: []string{"--version"}},
				{Name: "SVN", Command: "svn", VersionArgs: []string{"--version"}},
				{Name: "Mercurial", Command: "hg", VersionArgs: []string{"--version"}},
			},
		},
		{
			Title: "Terminal / CLI Utilities",
			Tools: []syscheck.ToolSpec{
				{Name: "grep", Command: "grep", VersionArgs: []string{"--version"}},
				{Name: "sed", Command: "sed", VersionArgs: []string{"--version"}},
				{Name: "awk", Command: "awk", VersionArgs: []string{"--version"}},
				{Name: "find", Command: "find", VersionArgs: []string{"--version"}},
				{Name: "curl", Command: "curl", VersionArgs: []string{"--version"}},
				{Name: "wget", Command: "wget", VersionArgs: []string{"--version"}},
				{Name: "jq", Command: "jq", VersionArgs: []string{"--version"}},
				{Name: "tar", Command: "tar", VersionArgs: []string{"--version"}},
				{Name: "make", Command: "make", VersionArgs: []string{"--version"}},
				{Name: "cmake", Command: "cmake", VersionArgs: []string{"--version"}},
				{Name: "ripgrep (rg)", Command: "rg", VersionArgs: []string{"--version"}},
				{Name: "fzf", Command: "fzf", VersionArgs: []string{"--version"}},
				{Name: "tmux", Command: "tmux", VersionArgs: []string{"-V"}},
				{Name: "vim", Command: "vim", VersionArgs: []string{"--version"}},
				{Name: "ssh", Command: "ssh", VersionArgs: []string{"-V"}},
				{Name: "rsync", Command: "rsync", VersionArgs: []string{"--version"}},
			},
		},
		{
			Title: "Containers & Cloud",
			Tools: []syscheck.ToolSpec{
				{Name: "Docker", Command: "docker", VersionArgs: []string{"--version"}},
				{Name: "Docker Compose", Command: "docker-compose", VersionArgs: []string{"--version"}},
				{Name: "Kubernetes CLI", Command: "kubectl", VersionArgs: []string{"version", "--client"}},
				{Name: "Terraform", Command: "terraform", VersionArgs: []string{"--version"}},
				{Name: "AWS CLI", Command: "aws", VersionArgs: []string{"--version"}},
				{Name: "gcloud", Command: "gcloud", VersionArgs: []string{"--version"}},
				{Name: "Azure CLI", Command: "az", VersionArgs: []string{"--version"}},
			},
		},
		{
			Title: "Package Managers",
			Tools: []syscheck.ToolSpec{
				{Name: "pip", Command: "pip", VersionArgs: []string{"--version"}},
				{Name: "pip3", Command: "pip3", VersionArgs: []string{"--version"}},
				{Name: "yarn", Command: "yarn", VersionArgs: []string{"--version"}},
				{Name: "pnpm", Command: "pnpm", VersionArgs: []string{"--version"}},
				{Name: "apt", Command: "apt", VersionArgs: []string{"--version"}},
				{Name: "brew", Command: "brew", VersionArgs: []string{"--version"}},
			},
		},
		{
			Title: "Data Engineering & Analytics Tools",
			Tools: []syscheck.ToolSpec{
				{Name: "dbt", Command: "dbt", VersionArgs: []string{"--version"}},
				{Name: "duckdb", Command: "duckdb", VersionArgs: []string{"--version"}},
				{Name: "psql", Command: "psql", VersionArgs: []string{"--version"}},
				{Name: "sqlite3", Command: "sqlite3", VersionArgs: []string{"--version"}},
				{Name: "jupyter", Command: "jupyter", VersionArgs: []string{"--version"}},
				{Name: "airbyte", Command: "airbyte", VersionArgs: []string{"--version"}},
				{Name: "kafka", Command: "kafka-topics", VersionArgs: []string{"--version"}},
			},
		},
	}
}
