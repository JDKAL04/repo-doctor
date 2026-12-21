"""What to look up in the guides, and what to say about a failed check when no AI model answers."""

ALWAYS = ["README project description and purpose", "README installation and usage instructions",
          "README usage examples", "project documentation structure"]

# check: (title, what to look up, impact, problem, change)
FIXES = {
    "Has a README": (
        "Write a README",
        "what a README should include", "high", "Visitors can't tell what this is.",
        "Add a README that says what the project does, how to install it and how to use it."),
    "README has install or run steps": (
        "Explain how to install and run it",
        "README installation and usage instructions", "high", "Visitors can't tell how to run it.",
        "Add a section with the exact commands to install and start it."),
    "README has a picture": (
        "Show what it looks like",
        "README banner image or screenshot", "medium", "Visitors have to run it to see what it looks like.",
        "Add a screenshot or a diagram near the top."),
    "README links to files that exist": (
        "Fix the broken links in the README",
        "README must not have any broken links", "high", "Some links lead nowhere.", "Fix or remove the links."),
    "Has a repo description": (
        "Describe the repo in one sentence",
        "help people find and follow your project", "medium", "Search results and lists show no summary.",
        "Write one sentence in the repo's About box."),
    "Has topics": (
        "Add topics to the repo",
        "repository topics", "low", "People who browse by topic won't find it.",
        "Add a few topics in the repo's About box."),
    "Has a licence": (
        "Decide on a licence",
        "choosing a license and adding a LICENSE file", "high", "Nobody else may legally reuse the code.",
        "If you want it to be reused, add a LICENSE file. If not, say so in the README."),
    "Has tests": (
        "Add tests",
        "require tests and other checks to improve the quality of your code", "high", "Nothing shows that it works, or that a change didn't break it.",
        "Add tests for the most important behaviour."),
    "Runs checks automatically": (
        "Run the tests on every push",
        "continuous integration workflow", "medium", "A broken change could go unnoticed.",
        "Run the tests on every push with GitHub Actions."),
    "Lists its dependencies": (
        "List what the project needs",
        "documenting dependencies for a reproducible environment", "high", "Others can't tell what it needs.",
        "Add the usual dependency file for the language."),
    "Has a contributing guide": (
        "Say how people can contribute",
        "CONTRIBUTING.md contribution guidelines", "low", "People don't know if or how they can help.",
        "If you want help, add a short CONTRIBUTING.md."),
    "Has a security policy": (
        "Say how to report a security problem",
        "security policy private vulnerability reporting", "low",
        "People don't know how to report a security problem privately.", "Add a short SECURITY.md."),
    "Has a release": (
        "Publish a release",
        "about GitHub releases", "low", "There is no marked version to download or refer to.",
        "Publish a release once it is stable."),
    "No secret files": (
        "Take files with secrets out of the repo",
        "leaked secrets committed to repository", "high", "Files that usually hold keys are public.",
        "Replace any real keys in them first, then remove the files and add them to .gitignore."),
    "No installed packages or built files": (
        "Take generated files out of the repo",
        "binary artifacts and large files in repository", "medium", "Files that a tool can make again hide the real code.",
        "Remove them and add them to .gitignore."),
    "No keys or passwords in the code": (
        "Take the keys out of the code",
        "secrets in source code", "high", "Anyone can read and use them.",
        "Replace them with new ones first, then load them from environment variables."),
    "No paths from one person's computer": (
        "Remove paths from your own computer",
        "remove hardcoded paths make code portable", "high", "It can't run anywhere else.",
        "Use paths relative to the project, or let the user choose them."),
    "Errors are not silently ignored": (
        "Stop ignoring errors silently",
        "silent failures error handling", "medium", "When something fails, nobody finds out.",
        "Catch only the error you expect, and log or report the rest."),
    "Debug mode is not switched on": (
        "Switch debug mode off by default",
        "debug mode disabled in production", "medium", "In production, error pages can show code and settings.",
        "Turn it on through an environment variable, off by default."),
}

# The failed checks that a change to a document can fix.
IN_DOCUMENTS = {"README has install or run steps", "README links to files that exist", "Has a README", "Has a licence",
                "Has a contributing guide", "Has a security policy"}

CODE_TOPICS = [
    "silent failures error handling", "catching broad exceptions", "input validation",
    "SQL injection parameterized queries", "secrets in source code", "OS command injection",
    "mutable default argument values", "misleading names and comments",
    "check assumptions and give clear error messages", "logging errors and sensitive data"]
CODE_TOPICS_FOR = {
    "JavaScript": ["Node.js security", "cross site scripting output encoding"],
    "TypeScript": ["TypeScript type assertions and any", "cross site scripting output encoding"],
    "Python": ["Python exceptions and resources", "Django security settings"],
}
