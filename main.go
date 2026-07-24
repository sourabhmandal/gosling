package main

import (
	"fmt"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/sambhavlabs/gosling/terminal"
)

var autocompleteCandidates = []string{
	"/repo_map",
	"/find_definition",
	"/find_references",
	"/grep_repo",
	"/exit",
}

const startupHelp = "Key bindings:\n" +
	"  Enter             send message\n" +
	"  Up / Down         move cursor within the input box\n" +
	"  Ctrl+N / Ctrl+J   insert a newline\n" +
	"  Tab               autocomplete\n" +
	"  Ctrl+L            clear screen\n" +
	"  Ctrl+C / Esc      quit\n" +
	"  PgUp / PgDn       scroll history"

func main() {
	m := terminal.StartTerminal(startupHelp, autocompleteCandidates)

	p := tea.NewProgram(&m, tea.WithAltScreen(), tea.WithMouseCellMotion())
	if _, err := p.Run(); err != nil {
		fmt.Println("error running program:", err)
	}
}
