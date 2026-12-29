# OpenClash Subscription Manager

用一份 YAML 把 Clash 目录和 URL 订阅合并成 Mihomo 配置，为 OpenAI、YouTube 等业务生成独立分组和按域名、IP 的分流规则。

Merge Clash YAML directories and URL subscriptions, deduplicate nodes, and generate service-specific routing for OpenClash and Mihomo.

## 全新 OpenWrt 一键安装

在已联网、剩余可写空间建议至少 150 MiB 的 x86_64 或 ARM64 OpenWrt 上，以 root 运行这条命令。

```sh
wget -O /tmp/openclash-manager-install.sh https://raw.githubusercontent.com/Zefrain/openclash-subscription-manager/main/openwrt/install.sh && sh /tmp/openclash-manager-install.sh
```

命令安装 OpenClash、Mihomo 和运行依赖，使用四个公开订阅生成并应用配置，同时启用订阅监控、小时检测和应急补池。安装完成后，在 LuCI 的 OpenClash 页面查看 `GPT-Merged.yaml`。

新装的 GPT 自动池需要节点至少通过两轮小时检测，再通过 GPT 业务复验。等待期间可在 OpenAI 组选择「节点选择」，再从该组手动选用一条候选线路。

自带订阅的部署方式以及已有设备的迁移步骤见 [OpenWrt 管理说明](openwrt/README.md)。

## 每日更新订阅

在 OpenClash 的「配置订阅」或 FlClash 的远程配置中导入以下链接，即可获取本项目的合并配置。

```text
https://zefrain.github.io/openclash-subscription-manager/clash.yaml
```

[发布工作流](.github/workflows/publish-subscription.yml)每天北京时间 06:17 触发，也可在 GitHub Actions 手动运行。它用仓库中的 `config.yaml` 生成配置，通过 Mihomo 校验后发布。上游下载或校验失败时，订阅地址继续提供上一份成功发布的配置。导入后可在「节点选择」中选择出口，节点连通性以客户端实测为准。

公开订阅发布合并后的总池。按小时检测、七天清退和热备筛选运行在 OpenWrt 管理模式。

## 快速开始

需要 Ruby（带 YAML）、Python 3 和 curl。示例已填入九个公开 Clash 订阅。第一次可以直接生成，再用 Mihomo 检查。

```sh
ruby build.rb config.yaml
mihomo -t -f generated/clash.yaml
```

需要持续维护时，运行 `ruby build.rb config.yaml --watch`。把新的 Clash YAML 放到 `inputs/` 或其子目录，监控会自动发现。独立生成模式输出文件，是否导入到客户端由使用者决定。

## 一个配置文件

`config.yaml` 集中定义来源目录、订阅 URL、输出路径、分组、规则顺序和验证选项。在 `sources` 下添加订阅时使用 `url`，给每个来源设置独立名称即可。

```yaml
sources:
  - directory: ./inputs
    pool: default
  - name: GitHub-Looomix-Fast
    url: https://raw.githubusercontent.com/looomix/Node-Configs/refs/heads/main/configs/clash/fast.yaml
    pool: default
```

目录来源默认递归发现 `.yaml` 和 `.yml`。也可在来源中设置相对目录的 `pattern`，例如 `**/GPT-*.{yaml,yml}`。监控中新增、修改或移走源文件后会重新生成。URL 来源按 `url_refresh_seconds` 刷新。节点从各来源的 `proxies` 读取，按连接字段去重，同名异线分别命名。一条线路即使同时属于多个池，出站定义也只写一份。

`groups` 的顺序决定规则优先级。`domains` 为域名后缀，`exact_domains` 为完整域名，`ips` 和 `cidrs` 支持 IPv4、IPv6。已有 GeoSite 数据的环境可用 `geosites`。用 `choices` 连接已有组或 DIRECT，用 `pools` 按来源池动态填充成员。健康检查参数放在组的 `health_check` 中。末尾用 `default_target` 吃掉未命中流量。

输出目录须在输入目录之外。生成结果通过原子替换写入。URL 失败、来源更新中或配置校验失败时，保留上一次完整结果。可在同一配置文件下启用内核校验。

```yaml
validation:
  mihomo: /etc/openclash/clash
  data_directory: /etc/openclash
```

## 当前配置的上游订阅

以下是 `config.yaml` 当前使用的公开来源。各地址也可按需要单独导入客户端。

| 来源 | Clash YAML 地址 |
| --- | --- |
| xrayvip | [free.yaml](https://www.xrayvip.com/free.yaml) |
| Free-VPN-Subscription | [Au1rxx](https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/clash.yaml) |
| wzmwayne-Proxy-Node | [AIO 全量](https://raw.githubusercontent.com/wzmwayne/proxy-node/main/output/aio-all/clash.yaml) |
| SnapdragonLee | [SystemProxy](https://raw.githubusercontent.com/SnapdragonLee/SystemProxy/master/dist/clash_config_extra.yaml) |
| Ermao | [二猫 Clash 订阅](https://www.ermao.net/sub/clash/ermao.net) |
| GitHub-Looomix-Fast | [Node-Configs Fast](https://raw.githubusercontent.com/looomix/Node-Configs/refs/heads/main/configs/clash/fast.yaml) |
| GitHub-Snakem | [proxypool](https://raw.githubusercontent.com/snakem982/proxypool/main/source/clash-meta-2.yaml) |
| GitHub-Kooker | [FreeSubsCheck 标准版](https://raw.githubusercontent.com/kooker/FreeSubsCheck/main/all.yaml) |
| GitHub-V2rayShare | [V2rayShare 标准版](https://raw.githubusercontent.com/firefoxmmx2/v2rayshare_subcription/main/subscription/clash_sub.yaml) |

个人订阅凭据和私有节点应保存在只允许管理员读取的本地配置中。

## OpenWrt 现网接入

[OpenWrt 管理模式](openwrt/README.md)包含完整的 [运行程序](openwrt/runtime)、[配置示例](openwrt/config.example.yaml)和[暂存工具](openwrt/stage_managed.py)。已安装 OpenClash 的设备可直接生成待安装目录。已有 `gpt-pool` 的设备可保留原规则、历史检测和当前热备。

- URL 订阅继续由 OpenClash 下载，项目同时扫描配置指定的本地目录。新节点通过地区与连接参数筛选后进入候选总池。
- 小时检测记录成功、明确失败和未知。至少七天、至少 168 次明确失败且从未成功，才触发清退。
- GPT、YouTube 和 Google 各自检测与入池，优先保留健康出口，低水位分级补池。全部失效时，第一条通过业务验证的线路可以率先接管。
- 发布前校验配置。提供者刷新失败时恢复上一份内容。新装时三个自动组从空池启动，手动组仍可用。

### 定时任务快速命令

部署程序后，在软路由上以 root 执行以下命令，依次预览计划、安装任务并核对实际定时表。

```sh
python3 -B /etc/openclash/gpt-pool/schedule.py --print
python3 -B /etc/openclash/gpt-pool/schedule.py
crontab -l | grep -F /etc/openclash/gpt-pool/
```

默认在每小时第 57 分钟检测节点，每分钟采样一次。修改管理配置中的 `detection.hourly_minute` 后，重新执行安装命令即可更新计划。重复安装只同步这两条任务。

启动业务监控、检查 cron 状态和手动检测的命令见 [OpenWrt 管理说明](openwrt/README.md#定时任务快速命令)。
