# 不问凡尘 · 护肝修改器 GUI 版 / WorldApart GUI Trainer

[![Version](https://img.shields.io/badge/version-3.6.3-green)]() [![Game](https://img.shields.io/badge/game-%E4%B8%8D%E9%97%AE%E5%87%A1%E5%B0%98-orange)]() [![Platform](https://img.shields.io/badge/platform-Windows%20x64-blue)]() [![Free](https://img.shields.io/badge/%E6%B0%B8%E4%B9%85%E5%85%8D%E8%B4%B9-yes-brightgreen)]()

**中文** | [English](#english)

《不问凡尘》（WorldApart）的修改器，**永久免费**，禁止倒卖。双击就能用，不用装 Python / .NET / VC++ 运行库。

下载：见右侧 Releases。

---

## 3.6.3 更新（2026-12-27）

### 背包物品删除面板升级

- **每个物品单独填删除数量**：勾选后在该行数量框填要删的个数（1 ~ 该格全部数量，超过自动按全部数量）
- **每行「全删」选项**：勾上 = 该物品整格全部删除（数量框锁定为该格总数），也可随时取消
- **搜索**：面板顶部新增搜索框（按物品名 / 物品 id 实时过滤），过滤结果可翻页；「清空」一键恢复全部；「反选」只作用于当前过滤结果
- **界面防遮挡重排**：物品名按像素截断、持有数量右对齐固定列、数量框与「全删」固定列互不重叠；每行加半透明暗条 + 文字加粗描边，夜间/白天都清晰
- 统计移到翻页行右侧：「筛出 N 格 · 共 N 格 M 件 · 勾选 K 格 · 将删 J 件」实时刷新

### 修复

- **同物品多堆叠按数量删除误扣其它格**：游戏原生 `Discard(itemId, n)` 在背包有多个相同物品堆叠时会每格各扣 n 个；现在仅单堆叠时走原生，多堆叠时只改目标格数量（精确删 N 个、不动其它堆叠）
- 删除完成提示补充「共删 N 件」

## 3.6.2 更新（2026-12-27）

### 修复

- **背包物品删除面板：读取后无法勾选**：勾选框改为画布自绘（金色对勾），整行任意位置可点切换；勾选状态在主线程创建（后台线程只传数据），勾选/取消/反选后统计「已勾选 N 格」即时刷新，跨页勾选保留
- **背包物品删除面板：上一页 / 下一页点击无反应**：翻页方法名与页号属性重名（页号把方法覆盖成数字导致调用报错），已拆开为独立页号 + 翻页函数；每页 16 格（8×2），翻页后仍保留已勾选项

## 3.6.1 更新（2026-12-27）

### 新增

- **背包物品删除（独立面板）**：物品添加页分类条「全部」右侧新增「背包物品删除」——点【读取背包】读当前背包 → 逐行勾选（多选 / 反选）→【删除选中】或【全部删除】；列表只显示名字和数量，已装备的标红且不可勾选
- **飞舟台：去掉驻守境界限制**（新增功能页，飞舟台后面）：清零 `TbHomeDispatch` 配置行的 `needRealm / needStage`，定人选面板的「境界 元婴及以上」需求行消失、驻守按钮立即可用（面板开着也会自动刷新）；关闭按原值还原

### 修复

- 物品添加页不再每行带「删除」按钮（改为上面的独立面板），面板按钮/统计/翻页不重叠

## 3.6.0 更新（2026-12-27）

### 新版本适配（游戏 12-27 更新，build 20261227）

- **全部固定地址重新抓取**：战斗无敌 / 一击必杀（AddOutputModifier / TryGetIncomingDebuffImmunity）、送礼好感倍增（AddIntimacy）、NPC 属性表（GetTotalAttr）、共修殿不消耗次数（BuildHint / Of 调用点）、本命法宝温养桩（EffectiveCount）——全部按新版本入口字节与边界重写
- **修复双修偶发失效**：新版新增双修配置行 1000025（required_resonance=180），旧表没有 → 结算时提示「双修配置不存在」。已补全
- **功法一键领悟修复**：新版领悟面板类挪到 `Game.UI.UPFLogic.LearnGongfa` 子命名空间、结算入口改为 `CompleteLearning`；领悟上限字段改为自动属性（`<comprehend_value_limit>k__BackingField`），读取已兼容两种命名
- **祭炼等级提升修复**：新版 `GrantForDebug` 被游戏收紧（永远拒绝）；改直接把祭炼 id 写入组件的已解锁集合（与 Grant 成功后的存档结果一致）再刷新
- **新增「删除背包物品」**：物品添加页每一行新增【删 除】按钮——数量框填 N 删 N 个、填 0 删全部；优先走游戏原生 Discard（与手动丢弃一致），被游戏拒绝时直接清空格子（重进存档后界面刷新、保存后彻底删除）。装备中 / 任务绑定物品由游戏自动拒绝，已装备格不会误删
- **旧版本弹窗提醒更新**：打开旧版本修改器联网检测到新版本后，自动弹窗提示（含更新说明），一键直达网盘下载页

## 3.5.7 更新（2026-12-25）

### 修复

- **最小化再点开后窗口无限变大**：Tk 还原窗口时会把系统边框（32px 横向）重新算进尺寸，无边框主窗一轮轮变大（980 → 1012 → …），内容缩在左上角、右侧/底部露出空白。现已彻底修复：还原瞬间（Map / Configure 事件）用客户区迭代校准把窗口锁回 980×864，并给最小化状态加了保护（客户区 0×0 时不参与校准）。实测连续最小化/还原、任务栏点开、托盘唤出、外部拉伸全部稳定 980×864。

## 3.5.6 更新（2026-12-25）

### 修复

- **任务栏不显示修改器图标**：主窗口改用 `WS_EX_APPWINDOW` 扩展样式（仅弹窗保持无边框覆盖），任务栏恢复按钮，可正常切回/预览
- **窗口右侧 / 底部多出一大片空白区域**：恢复客户区迭代校准（抵消系统边框），窗口严格 980×864、内容铺满
- 移除复活 NPC 选择窗的模态 `grab_set`，避免极端情况下关闭弹窗后主界面点不动

### 新增

- **右下角系统托盘**：左键单击 / 双击托盘图标唤出主界面（最小化后点一下即回）；右键菜单「打开主界面 / 显示背景图片（勾选态）/ 退出修改器」；退出时自动移除图标
- **背景图片开关**：右上角【景 / 隐】按钮（音效旁）一键显示 / 隐藏合影背景，纯水墨底兜底；选择持久化到 `%LOCALAPPDATA%\BWFMod\bg_show.txt`，托盘菜单同步可切

## 3.5.0 更新（2026-12-25）

### 新增

- **新增功能页（14 项）**：本命法宝（温养进度 / 祭炼等级 / 获得并装备）、灵宠御兽（指定阶位 / 培养免材料 / 出战气血倍率 / 技能倍率）、天象（主角回合倍率）、飞舟台（立即返程·驻守立即结算 / 物品奖励倍率 / 立即完成驻守 / 一键 +99 张全部派遣券）、共修殿（修为收益倍率 / 不消耗本月次数并显示剩余 99 次）、灵根通玄（免消耗材料）、太虚遗宫（助阵不限次数 / 免破阵匹配）、议事厅与家园营造（立即完成 / 营造材料一键补齐）
- **新增「小游戏」页**：双修 / 炼丹 / 炼器结算、功法一键领悟、疏经导脉、刮玉、说服、丹方探索、留影三项
- **双角色合影背景**（夜 / 昼随主题切换）+ 水墨描边风格界面；状态卡连上角色后只显示一行
- **八音盒提示音**（完成 / 失败），右上角「音 / 静」可开关
- **意见反馈**：填写后直接发到作者邮箱 `haochihc6@qq.com`（QQ 邮箱 SMTP 直发，带联系方式）
- 顶部按钮：说明 / 重新连接；新增全功能悬停放大提亮

### 修复

- 战斗「无敌 / 一击必杀」显示生效却不生效：TeamId 偏移修正为 0xa8，并改为按运行时元数据现场解析
- 飞舟台立即结算 / 倍率导致游戏崩溃：修正 Task 8 字节值类型传参、字典类解析、上下文句柄；兼容 BepInEx 插件占用入口
- 直接完成当前追踪任务改直连，不再依赖扩展桥；人物属性 / NPC 属性 / 基础功能改直连
- 共修殿开启后显示「本月剩余 0 次」→ 牌面两处调用点改指向 `mov eax,99; ret`，显示 99 次且可无限共修
- 弹窗无边框 + 同步主界面同款合影背景（压暗/提亮），修复弹窗右侧黑边、系统白框与首次打开卡顿
- 人物属性页文字、底部按钮、功能名可读性优化；白天模式输入框统一成宣纸白玻璃，不再出现黑块
- 打包修复：exe 内置 `PIL.PngImagePlugin`，玻璃底/弹窗背景生成不再回退

### 换新电脑

- 背景图与提示音打包进 exe，首次运行自动释放到 `%LOCALAPPDATA%\BWFMod\ui` 并自动连接游戏（已模拟全新环境验证）

## 3.3.0 更新（2026-12-13）

### 新增

- **时间消耗归零**：走路 / 闭关 / 修炼不再推进日期
- **拍卖报名免费**、**突破必成功**、**突破材料一键备齐**
- **丹方手册全收齐** / **全部功法直接解锁** / **全部声望拉满** / **全部 NPC 好感拉满**
- **NPC 复活（全部陨落）**：寿元 +50、回原场景、状态置存活

### 修复

- 游戏 Steam 更新后固定地址补丁失效 → 连接时自动重新解析 RVA 并校验入口字节
- 经验倍率改到函数入口打补丁；无限生命战斗内不回满；时间归零残留补丁误判

### 移除

- 采集倍率（当前构建尾跳转结构，硬替换会崩）、战斗直接获胜（需 Update 级 hook）、宗门贡献（写入不生效）

## 3.2.0 更新（2026-12-12）

### 修复（游戏更新后失效的部分）

- **采集倍率 / 经验倍率**：游戏换了函数序言、跳转桩层数也变了，全部按当前版本重抓重写。
  采集倍率顺带修了一个老 bug —— 写回结果被 `pop rax` 覆盖，之前其实从未真正生效过。
- **炼丹天赋（7 项）**：以前点「执行」直接报参数不匹配，现在改成配置面板，
  下拉选天赋（带当前 N/5）+ 填等级，写入走游戏原生 `SetTalentRank` 并读回确认。
- **寿元**：角色年龄大于填写值时游戏会拒绝，现在提示改成中文并带实际年龄，默认值 9999。
- **背包数量批量修改**：不再动灵石、宗门/城镇贡献、修为经验、任务道具、功法书、法宝与器胚，
  只改普通可堆叠道具，并在结果里说明跳过多少项。
- **NPC 属性**：下拉只列游戏支持的 9 项（生命上限 / 灵力上限 / 攻击 / 防御 / 速度 /
  暴击率 / 暴击伤害 / 抗暴 / 暴伤减免），百分比项带标注。
- **留影「阶段 subId」**：从手填数字改成按角色联动的下拉。subId 是配置键，
  每个角色不同（苏倾盏 11/12/13、咪咪 1/2/3、多数 10/11/12），手填必然报错。
- 状态栏不再把上一次会话的「已生效」当新消息重播；报错统一转中文短句。

### 新增

- **境界突破解锁（实验）**：进阶功能页左栅一个开关。实测游戏拦「更高境界暂未开放」
  不是靠 `CombatModel` 上的封锁布尔，而是靠 `TbCultivateLayer.version_required`（结丹中期往后要
  版本 4，当前是 3），所以这个开关打开也不一定能突破，留着仅供后续定位闸门。
- 默认值固定：背包 99 / 寿元 9999 / 善恶 9999 / 炼器经验 9999 / 炼器天赋点 999 /
  炼丹经验 9999 / 两个倍率 10。
- 标题栏标注「永久免费」。

### 页面

```
基础功能   左 11 项开关 + 右 9 项数值（含炼丹天赋配置面板）
进阶功能   状态 / 结算+小游戏 / 法宝与NPC 三组 30 项
物品添加   1053 条物品，8 个分类，可按名字或 ID 搜，填数量一键添加
人物属性   42 项属性，三列分页，改完批量保存
法宝与NPC  左法宝（实例属性/词条/品质）右 NPC（属性/好感/功法）
```

## 使用

1. 先开游戏，进到存档里（别停在主菜单）
2. 双击 exe，UAC 点「是」（必须管理员，否则读不到内存）
3. 等顶部出现「已连接角色：xxx」
4. 切到想用的页面

单文件 exe，第一次运行解压组件约半分钟，之后几秒。配置写在 `%LOCALAPPDATA%\BWFMod`。

### 换新电脑

- Windows 10 / 11 64 位；不支持 Win7、32 位、ARM
- SmartScreen 会拦（未签名）→「更多信息」→「仍要运行」
- 360 / 火绒大概率报毒，加白名单即可
- 游戏以管理员运行时，修改器也要管理员
- 游戏更新后：反射类功能会自动重新扫描；倍率 hook 与固定地址补丁可能需要重新适配

---

## 免责声明

1. 本修改器仅供个人学习、研究交流使用，请勿用于任何商业用途。
2. 使用本工具产生的一切后果（包括但不限于游戏账号封禁、数据异常）由使用者自行承担。
3. 请在下载后 24 小时内删除本程序，支持正版游戏。
4. 本程序不收集任何个人信息，所有数据均保留在本地。
5. 基础功能与进阶功能借鉴自 B 站 UP 主「筑基蛋」「铁胆龟龟侠」，特此致谢，相关实现与创意归原作者所有。
6. 使用中如遇问题欢迎反馈：B 站搜索「筑基蛋」或「铁胆龟龟侠」，可在视频评论区留言或私信。
7. 继续使用即表示您已阅读并同意以上条款。

---

## English

GUI trainer for WorldApart. **Free forever**, do not resell. Single exe, no Python / .NET / VC++ runtime needed.

**3.5.7 (2026-12-25):** fixed window growing endlessly after minimize/restore (Tk re-applies its cached 32px frame on restore); size is now re-fitted on Map/Configure with an iconic-guard, verified stable 980×864 across repeated minimize/restore, tray wake and external resize.

**3.5.6 (2026-12-25):** taskbar icon restored (WS_EX_APPWINDOW), system tray icon (left-click show, right-click menu: open / toggle background / quit), background-photo toggle (景/隐, persisted), fixed extra blank area (strict 980×864 client), removed modal grab on NPC revive picker.

**3.5.0 (2026-12-25):** full 3.4–3.5 feature release: 14 new-feature tools (artifact / pet / weather / feitai dispatch / joint practice / root / ruin / homestead), minigame tab, photo background with ink-wash UI, music-box SFX, in-app email feedback, borderless dialogs using the main background; fixed one-hit-kill & invincibility hooks, feitai crash, joint-practice count display, instant quest completion, NPC attributes; fresh-PC ready (background & SFX embedded).\n\n**3.2.0 (2026-12-12):** gathering & EXP multiplier hooks rebuilt against the current game build (and a long-standing EAX overwrite bug fixed), alchemy talent editor, photo-stage picker, bag batch-edit now skips currency / virtual items / quest items / skill books / artifacts, NPC attribute list restricted to the 9 supported stats, Chinese error messages, new default values.

Run the game, enter a save, then launch the exe as administrator.

For personal study only.
