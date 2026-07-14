package main

import "github.com/sambhavlabs/goose/syscheck"

func main() {
	syscheck.SystemToolsScan("context/system_resources.md")
}
