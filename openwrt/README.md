# OpenWrt 管理模式

本目录提供候选节点管理、小时检测、七天清退、应急补池和热发布程序。节点凭据、运行配置和检测账本都存放在设备上。

## 一键安装

在已经联网的 x86_64 或 ARM64 OpenWrt 上，以 root 执行。

```sh
wget -O /tmp/openclash-manager-install.sh https://raw.githubusercontent.com/Zefrain/openclash-subscription-manager/main/openwrt/install.sh && sh /tmp/openclash-manager-install.sh
```

设备需要能访问 OpenWrt 软件源、GitHub 和所选订阅的 URL。建议预留至少 150 MiB 可写空间。安装器使用设备的软件包管理器安装依赖与 OpenClash，下载 Mihomo 与地区数据。原版 `dnsmasq` 会按 OpenClash 的依赖换成 `dnsmasq-full`，保留原 DHCP 配置。它先生成并校验两个配置，再选择 `GPT-Merged.yaml`、启动 OpenClash、注册定时任务并启用监控服务。已有运行中的 OpenClash 或管理池时，请走下方迁移流程。

有自定义来源时，先将 [配置示例](config.example.yaml) 保存成管理员可读的 `/root/config.yaml`，在同一文件中维护目录、URL、业务分组、规则顺序和检测参数，再执行 `sh /tmp/openclash-manager-install.sh /root/config.yaml`。目录使用绝对路径时，除安装器创建的 `/etc/openclash/inputs` 外，应事先建立。目录下新增标准 Clash YAML 时无需逐个登记。

安装后修改 `/etc/openclash/gpt-pool/profile-builder/config.yaml`，可将其他订阅或业务域名加入监控。三个自动池由各自的检测填充。全新安装时，GPT 自动池须等节点至少通过两轮小时检测和 GPT 业务复验。等待期间可在 OpenAI 组切到「节点选择」，再手动从候选总池选择线路。启动验证失败时恢复原配置和任务表，已安装的软件包可供再次尝试。

## 手动暂存和部署

在已有 OpenClash、Mihomo、地区数据、Ruby（带 YAML）、Python 3 和 curl 的设备上，可以先暂存校验。已有规则可放入 `routing`，业务规则的位置由列表中的分组项决定。

```sh
cp openwrt/config.example.yaml openwrt/config.local.yaml
chmod 600 openwrt/config.local.yaml
mkdir -p /etc/openclash/inputs
python3 openwrt/stage_managed.py openwrt/config.local.yaml /tmp/openclash-managed
```

在软路由运行暂存命令。它读取配置声明的目录和 URL，对节点做地区筛选与去重，生成输入配置、运行配置、三个空热备池和空账本。合并配置、节点提供者和检测配置会给形似科学计数法的 REALITY 短 ID 加引号，以保留订阅中的原始字符串。两份 YAML 都通过当前 Mihomo 内核校验后，才会交付暂存目录。暂存过程不切换 OpenClash。

| 暂存内容 | 安装位置或用途 |
| --- | --- |
| `gpt-pool/` | `/etc/openclash/gpt-pool/`，包括唯一生效的 `profile-builder/config.yaml` |
| `config/GPT-Merged.yaml` | `/etc/openclash/config/GPT-Merged.yaml`，供 OpenClash 应用 |
| `proxy_provider/` | 按文件安装至 `/etc/openclash/proxy_provider/` |
| `init.d/` | 安装到 `/etc/init.d/`，权限 0755 |
| `layout-hook.sh` | 合入 OpenClash 自定义覆写脚本的最后一个 `exit` 之前 |
| `crontab.managed` | 暂存时生成的两条任务预览 |
| `GPT-Merged.yaml` | 运行配置的校验产物 |

安装前确认目标路径和提供者名称空闲。安装后在 OpenClash 应用 `config/GPT-Merged.yaml`，再执行下方快速命令。自动池由检测逐步填充。当前候选总池仍可从手选组访问。

## 定时任务快速命令

用 root 执行这段命令。安装器读取生效的 `profile-builder/config.yaml`，只同步项目的小时检测和每分钟采样任务，保留其他 root 任务。修改 `hourly_minute` 后重新执行第一条即可。

```sh
python3 -B /etc/openclash/gpt-pool/schedule.py
for service in gpt-profile-builder gpt-media-refill gpt-google-refill; do
  "/etc/init.d/$service" enable
  "/etc/init.d/$service" start
done
```

仅预览计划、检查实际任务，或手动运行一次 ChatGPT 检测。

```sh
python3 -B /etc/openclash/gpt-pool/schedule.py --print
crontab -l | grep -F /etc/openclash/gpt-pool/
/etc/init.d/cron status
/bin/nice -n 10 /usr/bin/python3 -B /etc/openclash/gpt-pool/probe.py
```

小时检测可能持续较久，`logread -e gpt-week` 可以查看进度。已有一轮检测在执行时，由原探测锁防止重复启动。

## 已有 gpt-pool 的设备

保留设备上的 `observations.yaml`、`catalog.json`、`hot.json`、已下载订阅和运行配置。将 [运行程序](runtime/) 和根目录的 `build.rb`、`live_config.rb`、`watch_live.py` 暂存在旁路目录，用当前私有 YAML 验证。

旧配置以 `service_groups` 声明业务组时，可在本机运行 `ruby export_live_config.rb /etc/openclash/gpt-pool <私有目录>/config.yaml`。生成文件权限为 0600，含原订阅和规则顺序。已经使用 `profile-builder/config.yaml` 的设备直接沿用该文件。

准备切换时，先备份现有脚本和监听服务。确认没有提供者待刷新，再在监听空闲时替换程序。运行 `python3 -B watch_live.py --verify-and-apply` 会校验规则、组和提供者与原配置一致，再执行热加载。校验或加载失败时恢复原运行配置。恢复旧版时保留当前账本和现有节点。

## 检测和状态

`detection` 可配置批量测试大小、并发数、小时任务分钟、清退门槛和目标热备规模。默认每小时第 57 分钟检测，清退至少要求 168 小时、168 次明确失败且从未成功。检测内核启动失败的批次标记为未知，其余批次继续。

Google 和 YouTube 共用 `Video-Hot Auto`。视频备用节点须通过 Google 首页两轮检查和 YouTube 小样本、大样本下载。运行中的自动组连续两次分钟采样都显示活跃的视频下载低于 `detection.video_stall_mbps` 时复测备用。备用实测至少快 25%，且至少快 0.5 Mbps，才提升为首选并重连原线路上的视频连接。默认低速阈值为 2 Mbps，测速换线间隔为 `detection.video_switch_cooldown_seconds`，默认 300 秒。探测依据是路由器看到的下载速度。故障切换沿用 Mihomo 健康检查。

- `status.json` 给出本轮进度。
- `observations.yaml` 记录成功、失败和未知，用于后续筛选和清退。
- `hot.json` 给出三个业务池的成员和最近检测状态。日常看 OpenClash 对应策略组即可。
- `logread -e gpt-week` 和 `logread -e gpt-routes` 分别查看小时检测和应急补池。

仓库的公开订阅继续由独立生成模式维护，设备的测试结果和私有节点留在设备中。
