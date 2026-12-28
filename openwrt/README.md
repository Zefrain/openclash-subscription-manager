# OpenWrt 现网适配

本目录适配已有 `gpt-pool` 管理器、运行 `GPT-Merged.yaml` 的 OpenClash 环境。先确认 `profile.rb`、`policy.rb`、`services.py`、`probe.py` 和原启动钩子均存在。全新 OpenClash 环境可直接使用项目根目录的独立生成模式。

## 准备与验收

1. 在软路由备份 `gpt-pool` 中的旧脚本、运行配置及两个原监听服务。使用 `patch --dry-run -p1` 在旧脚本的副本验证 `gpt-pool.patch` 能精确应用。
2. 在软路由执行 `ruby export_live_config.rb /etc/openclash/gpt-pool <私有目录>/config.yaml`。导出器从当地 UCI 读取启用的 URL、下载选项和原有规则顺序。YAML 权限为 0600，里面的 URL 和规则只用于本机部署。
3. 复制 `build.rb`、`live_config.rb` 和 `watch_live.py` 至 `gpt-pool/profile-builder/`。在该目录准备私有 `inputs/` 和导出的单份 `config.yaml`。目录来源无需逐个登记文件。URL 在 `sources[].url` 声明，OpenClash 内的订阅行由配置同步。
4. 使用应用补丁后的 `policy.rb layout <运行配置的副本> <私有 config.yaml>` 生成候选。逐项比较原规则和组，再执行 Mihomo `-t` 校验。现网迁移时，规则、组、提供者和其他设置都应完全相同。
5. 确认没有尚待发布的提供者刷新，再停用旧的文件合并监听，将校验过的脚本装入原路径。运行 `python3 -B watch_live.py --verify-and-apply`，验证一致性后热加载，失败时恢复原运行配置。成功后将 `gpt-profile-builder.init` 安装为 `/etc/init.d/gpt-profile-builder`，设为可执行并启用。

正常运行时修改私有 `config.yaml` 即可调整目录、URL、分组和命中规则。当前已知热备组仍由原检测服务填充，短时不可用继续按原规则观察。检测临时内核启动失败的批次标记为未知，七天清退只使用明确失败。回退时先停用新监听，再从备份恢复相应脚本和旧监听，保留当前检测账本。
