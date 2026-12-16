# Sourced by setup.sh (bash) and claude-token.sh (zsh): this laptop's SSH alias
# on the always-on Mac. One alias and one key per laptop, so revoking one
# leaves the others working. See the table in README.md.
laptop_host_alias() {
    local name
    name="$(scutil --get LocalHostName)"
    case "$name" in
        Tanvis-Big-MacBook-Pro*) echo "big-macbook" ;;
        Tanvis-MacBook-Air*)     echo "macbook-air" ;;
        *) printf '%s\n' "${name#Tanvis-}" | tr '[:upper:]' '[:lower:]' ;;
    esac
}
