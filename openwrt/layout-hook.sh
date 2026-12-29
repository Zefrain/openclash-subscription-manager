# Insert before the final exit in OpenClash's custom overwrite script.
profile_path=${CONFIG_FILE:-$1}
if [ "${profile_path##*/}" = GPT-Merged.yaml ] && [ -f /etc/openclash/gpt-pool/policy.rb ]; then
    /usr/bin/ruby -E UTF-8 /etc/openclash/gpt-pool/policy.rb layout "$profile_path" || exit 1
fi
