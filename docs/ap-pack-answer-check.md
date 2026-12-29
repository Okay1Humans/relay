# AP Calculus pack: answer sheet for checking

Every question in the pack with its answer and explanation. Tick each box once you agree with the math and the Chinese. Do not share this with participants.

Drafted with AI assistance (Claude).

## Day 1: Limits: where is it heading?

- [ ] **Find the limit of (x² − 25)/(x − 5) as x → 5.**
  - 求 x → 5 时 (x² − 25)/(x − 5) 的极限。
  - Answer: **10**
  - Why: The fraction equals x + 5 everywhere except x = 5, so it heads to 10.
  - 除了 x = 5 以外，这个分式都等于 x + 5，所以极限是 10。

- [ ] **f(3) is undefined, but f(x) → 6 as x → 3 from both sides. What does the graph have at x = 3?**
  - f(3) 没有定义，但 x 从两边趋近 3 时 f(x) → 6。图像在 x = 3 处有什么？
  - Answer: **A hole** / 一个空心点
  - Why: Both sides meet at height 6 and only the point itself is missing.
  - 左右两边都到达高度 6，只是缺了那一个点。

- [ ] **f(x) = x² + 1 for x < 2, and f(x) = kx − 1 for x ≥ 2. Choose k so the two pieces meet.**
  - 当 x < 2 时 f(x) = x² + 1；当 x ≥ 2 时 f(x) = kx − 1。选一个 k，让两段接上。
  - Answer: **Gap between them between 0 and 0.05**
  - Why: Set the two values equal: 5 = 2k − 1, so k = 3. On the exam you solve exactly this equation.
  - 令两个值相等：5 = 2k − 1，所以 k = 3。考试时列的就是这个方程。

- [ ] **Find the limit of (6x² + 5)/(2x² − x) as x → ∞.**
  - 求 x → ∞ 时 (6x² + 5)/(2x² − x) 的极限。
  - Answer: **3**
  - Why: For huge x only the highest powers matter: 6x²/2x² = 3.
  - x 很大时只有最高次项重要：6x²/2x² = 3。

## Day 2: What a derivative tells you

- [ ] **f(x) = x². Find the average rate of change from x = 1 to x = 4.**
  - f(x) = x²，求从 x = 1 到 x = 4 的平均变化率。
  - Answer: **5**
  - Why: (16 − 1)/(4 − 1) = 5.
  - (16 − 1)/(4 − 1) = 5。

- [ ] **A line cuts f(x) = x² at x = 3 and at x = 3 + h. Shrink h until its slope is within 0.05 of the tangent slope.**
  - 一条直线与 f(x) = x² 相交于 x = 3 和 x = 3 + h。缩小 h，让它的斜率与切线斜率相差不超过 0.05。
  - Answer: **Slope of the line between 6 and 6.05**
  - Why: The slope is 6 + h. As h → 0 it heads to 6, which is f′(3). That limit is the definition of the derivative.
  - 斜率等于 6 + h。当 h → 0 时趋近 6，也就是 f′(3)。这个极限就是导数的定义。

- [ ] **W(t) is the water in a tank, in liters, after t minutes. What does W′(5) = −3 mean?**
  - W(t) 是 t 分钟后水箱里的水量（升）。W′(5) = −3 表示什么？
  - Answer: **At 5 minutes, the water is falling at 3 liters per minute** / 第 5 分钟时，水量正以每分钟 3 升的速度减少
  - Why: Free-response graders look for three things: the time, the direction, and the units (liters per minute).
  - 简答题通常要写清三点：时刻、增减方向、单位（升/分钟）。

- [ ] **At x = 0, the function f(x) = |x| is:**
  - 函数 f(x) = |x| 在 x = 0 处：
  - Answer: **Continuous but not differentiable** / 连续但不可导
  - Why: The graph has no break, but the slope is −1 on the left and 1 on the right, so there is no single tangent slope.
  - 图像没有断开，但左边斜率是 −1，右边是 1，没有唯一的切线斜率。

## Day 3: The rules that do the work

- [ ] **f(x) = 4x³ − 5x. Find f′(2).**
  - f(x) = 4x³ − 5x，求 f′(2)。
  - Answer: **43**
  - Why: f′(x) = 12x² − 5, so f′(2) = 48 − 5 = 43.
  - f′(x) = 12x² − 5，所以 f′(2) = 48 − 5 = 43。

- [ ] **h(x) = f(x)·g(x), with f(2) = 3, f′(2) = 4, g(2) = 5, g′(2) = −1. Find h′(2).**
  - h(x) = f(x)·g(x)，已知 f(2) = 3，f′(2) = 4，g(2) = 5，g′(2) = −1。求 h′(2)。
  - Answer: **17**
  - Why: f′g + fg′ = 4·5 + 3·(−1) = 17. Multiplying the two derivatives (−4) is the classic mistake.
  - f′g + fg′ = 4·5 + 3·(−1) = 17。直接把两个导数相乘（−4）是经典错误。

- [ ] **What is the derivative of sin(3x²)?**
  - sin(3x²) 的导数是什么？
  - Answer: **6x · cos(3x²)**
  - Why: Outside: sin becomes cos, inside untouched. Then multiply by (3x²)′ = 6x.
  - 外层：sin 变 cos，内层不变。再乘以 (3x²)′ = 6x。

- [ ] **Find dy/dx on the circle x² + y² = 25 at the point (3, 4). Use a decimal.**
  - 求圆 x² + y² = 25 在点 (3, 4) 处的 dy/dx，用小数表示。
  - Answer: **-0.75 (accepts ±0.005)**
  - Why: dy/dx = −x/y = −3/4 = −0.75.
  - dy/dx = −x/y = −3/4 = −0.75。

## Day 4: Using derivatives: best, fastest, turning

- [ ] **f is differentiable everywhere. f′ changes from positive to negative at x = 2. At x = 2, f has:**
  - f 处处可导，f′ 在 x = 2 处由正变负。f 在 x = 2 处有：
  - Answer: **A local maximum** / 极大值
  - Why: Rising, then falling: a peak.
  - 先升后降，就是一个峰。

- [ ] **Cut a square of side x from each corner of a 12 cm × 12 cm sheet and fold up the sides. Find the x that gives the largest box.**
  - 从 12 厘米见方的纸板四角各剪去边长 x 的正方形，折成无盖盒子。找出让体积最大的 x。
  - Answer: **Volume between 127.9 and 128**
  - Why: V = x(12 − 2x)², and V′ = (12 − 2x)(12 − 6x). It is zero inside the interval at x = 2, giving 128 cm³.
  - V = x(12 − 2x)²，V′ = (12 − 2x)(12 − 6x)。区间内 V′ = 0 的点是 x = 2，体积为 128 立方厘米。

- [ ] **A circle's radius grows at 2 cm/s. How fast is its area growing when the radius is 5 cm? Use a decimal.**
  - 圆的半径以 2 厘米/秒增长。半径为 5 厘米时，面积增长得多快？用小数表示。
  - Answer: **62.83 cm²/s (accepts ±0.3)**
  - Why: A = πr², so dA/dt = 2πr·(dr/dt) = 2π·5·2 = 20π ≈ 62.8.
  - A = πr²，所以 dA/dt = 2πr·(dr/dt) = 2π·5·2 = 20π ≈ 62.8。

- [ ] **Where is the inflection point of f(x) = x³ − 6x² + 4? Give x.**
  - f(x) = x³ − 6x² + 4 的拐点在哪里？写出 x。
  - Answer: **2**
  - Why: f″(x) = 6x − 12 changes sign at x = 2.
  - f″(x) = 6x − 12 在 x = 2 处变号。

## Day 5: Integrals: adding up change

- [ ] **Find ∫ from 0 to 3 of (2x + 1) dx.**
  - 求 ∫ 从 0 到 3 (2x + 1) dx。
  - Answer: **12**
  - Why: F(x) = x² + x, so F(3) − F(0) = 12.
  - F(x) = x² + x，所以 F(3) − F(0) = 12。

- [ ] **The exact area under y = x² from 0 to 3 is 9. Use enough left-endpoint rectangles to get within 0.25 of it.**
  - y = x² 在 0 到 3 下方的面积恰好是 9。用足够多的左端点矩形，让误差不超过 0.25。
  - Answer: **Total of the rectangles between 8.75 and 9**
  - Why: You need at least 54. The left-endpoint sum stays too small because y = x² is increasing on this interval.
  - 至少需要 54 个。因为 y = x² 在这个区间上递增，左端点矩形的总和一直偏小。

- [ ] **A particle moves along a line with velocity v(t) = t² − 4 m/s. Find its displacement from t = 0 to t = 3.**
  - 质点沿直线运动，速度 v(t) = t² − 4（米/秒）。求从 t = 0 到 t = 3 的位移。
  - Answer: **-3 m**
  - Why: t³/3 − 4t from 0 to 3 gives 9 − 12 = −3. It ends 3 m behind where it started. Total distance is a different question: that needs |v(t)|.
  - t³/3 − 4t 从 0 到 3 是 9 − 12 = −3，最后停在起点后方 3 米。总路程是另一个问题，要对 |v(t)| 积分。

- [ ] **g(x) = ∫ from 1 to x of √(1 + t³) dt. Find g′(2).**
  - g(x) = ∫ 从 1 到 x √(1 + t³) dt，求 g′(2)。
  - Answer: **3**
  - Why: g′(x) = √(1 + x³), so g′(2) = √9 = 3. No antiderivative needed.
  - g′(x) = √(1 + x³)，所以 g′(2) = √9 = 3，不需要求原函数。

## Day 6: Area and volume

- [ ] **Which integral, from 0 to 1, gives the area between y = x and y = x²?**
  - 在 0 到 1 上，哪个积分表示 y = x 与 y = x² 之间的面积？
  - Answer: **∫ (x − x²) dx**
  - Why: At x = 0.5, x is 0.5 and x² is 0.25, so y = x is on top.
  - 在 x = 0.5 处，x 是 0.5，x² 是 0.25，所以 y = x 在上面。

- [ ] **Find the area between y = 4x and y = x². Use a decimal.**
  - 求 y = 4x 与 y = x² 之间的面积，用小数表示。
  - Answer: **10.667 (accepts ±0.02)**
  - Why: They cross at 0 and 4. ∫ (4x − x²) dx = 32 − 64/3 = 32/3 ≈ 10.67.
  - 交点在 0 和 4。∫ (4x − x²) dx = 32 − 64/3 = 32/3 ≈ 10.67。

- [ ] **Spin the region under y = √x, from x = 0 to x = 4, around the x-axis. Find the volume as a decimal.**
  - 把 y = √x 在 x = 0 到 4 下方的区域绕 x 轴旋转，求体积，用小数表示。
  - Answer: **25.13 (accepts ±0.1)**
  - Why: π∫ (√x)² dx = π∫ x dx = 8π ≈ 25.13.
  - π∫ (√x)² dx = π∫ x dx = 8π ≈ 25.13。

- [ ] **Same curve, but now you choose where to stop. Pick b so the solid has a volume close to 100.**
  - 还是这条曲线，这次由你决定终点。选择 b，让体积接近 100。
  - Answer: **Volume between 99 and 101**
  - Why: πb²/2 = 100 gives b = √(200/π) ≈ 7.98.
  - 由 πb²/2 = 100 得 b = √(200/π) ≈ 7.98。

## Day 7: Differential equations

- [ ] **What is a correct first step for solving dy/dx = xy, with y > 0?**
  - 解 dy/dx = xy（y > 0），正确的第一步是：
  - Answer: **(1/y) dy = x dx**
  - Why: All the y on one side and all the x on the other. Then integrate: ln y = x²/2 + C.
  - y 全在一边，x 全在另一边。然后积分：ln y = x²/2 + C。

- [ ] **dy/dt = 0.5y and y(0) = 4. Find y(2) as a decimal.**
  - dy/dt = 0.5y，y(0) = 4。求 y(2)，用小数表示。
  - Answer: **10.873 (accepts ±0.05)**
  - Why: y = 4e^(0.5t), so y(2) = 4e ≈ 10.87.
  - y = 4e^(0.5t)，所以 y(2) = 4e ≈ 10.87。

- [ ] **In the slope field of dy/dx = x − y, what does the segment at (2, 2) look like?**
  - 在 dy/dx = x − y 的斜率场中，点 (2, 2) 处的小线段是什么样的？
  - Answer: **Horizontal** / 水平
  - Why: The slope there is 2 − 2 = 0.
  - 该点斜率是 2 − 2 = 0。

- [ ] **In a simple model, 200 mg of caffeine fades as A = 200e^(−kt). Choose k so about 100 mg is left after 5 hours.**
  - 在一个简化模型中，200 毫克咖啡因按 A = 200e^(−kt) 减少。选择 k，让 5 小时后约剩 100 毫克。
  - Answer: **Left after 5 hours between 99 and 101**
  - Why: Half is left when e^(−5k) = 1/2, so k = ln 2/5 ≈ 0.139. The half-life is always ln 2/k.
  - 剩一半时 e^(−5k) = 1/2，所以 k = ln 2/5 ≈ 0.139。半衰期总是 ln 2/k。

## Quiz questions

### Limits

- [ ] **Find the limit of (x² − 16)/(x − 4) as x → 4.**
  - 求 x → 4 时 (x² − 16)/(x − 4) 的极限。
  - Answer: **8**
  - Why: It equals x + 4 for x ≠ 4, so the limit is 8.
  - x ≠ 4 时它等于 x + 4，所以极限是 8。

- [ ] **Find the limit of (x² − 36)/(x − 6) as x → 6.**
  - 求 x → 6 时 (x² − 36)/(x − 6) 的极限。
  - Answer: **12**
  - Why: It equals x + 6 for x ≠ 6, so the limit is 12.
  - x ≠ 6 时它等于 x + 6，所以极限是 12。

### What a derivative means

- [ ] **P(t) is the number of people in a museum t hours after opening. What does P′(3) = −20 mean?**
  - P(t) 是博物馆开门 t 小时后馆内的人数。P′(3) = −20 表示什么？
  - Answer: **At 3 hours, the number is falling at 20 people per hour** / 第 3 小时，人数正以每小时 20 人的速度减少
  - Why: P′ is a rate at one instant, in people per hour.
  - P′ 是某一瞬间的变化率，单位是人/小时。

- [ ] **H(t) is the temperature of tea, in °C, t minutes after pouring. What does H′(4) = −2 mean?**
  - H(t) 是倒茶 t 分钟后茶的温度（°C）。H′(4) = −2 表示什么？
  - Answer: **At 4 minutes, the tea is cooling at 2 °C per minute** / 第 4 分钟，茶正以每分钟 2 °C 的速度变凉
  - Why: H′ is a rate at one instant, in °C per minute.
  - H′ 是某一瞬间的变化率，单位是 °C/分钟。

### Product rule

- [ ] **h(x) = f(x)·g(x), with f(1) = 2, f′(1) = 3, g(1) = 4, g′(1) = 5. Find h′(1).**
  - h(x) = f(x)·g(x)，已知 f(1) = 2，f′(1) = 3，g(1) = 4，g′(1) = 5。求 h′(1)。
  - Answer: **22**
  - Why: f′g + fg′ = 3·4 + 2·5 = 22.
  - f′g + fg′ = 3·4 + 2·5 = 22。

- [ ] **h(x) = f(x)·g(x), with f(1) = 5, f′(1) = 2, g(1) = 3, g′(1) = 4. Find h′(1).**
  - h(x) = f(x)·g(x)，已知 f(1) = 5，f′(1) = 2，g(1) = 3，g′(1) = 4。求 h′(1)。
  - Answer: **26**
  - Why: f′g + fg′ = 2·3 + 5·4 = 26.
  - f′g + fg′ = 2·3 + 5·4 = 26。

### Chain rule

- [ ] **What is the derivative of (x² + 1)³?**
  - (x² + 1)³ 的导数是什么？
  - Answer: **6x(x² + 1)²**
  - Why: 3(x² + 1)² times the derivative of the inside, 2x.
  - 3(x² + 1)² 再乘以内层的导数 2x。

- [ ] **What is the derivative of (x² + 5)⁴?**
  - (x² + 5)⁴ 的导数是什么？
  - Answer: **8x(x² + 5)³**
  - Why: 4(x² + 5)³ times the derivative of the inside, 2x.
  - 4(x² + 5)³ 再乘以内层的导数 2x。

### Maximums and minimums

- [ ] **f′(x) = (x − 1)(x − 5). At which x does f have a local **maximum**?**
  - f′(x) = (x − 1)(x − 5)。f 在哪个 x 处取得**极大值**？
  - Answer: **1**
  - Why: f′ goes from + to − at x = 1. At x = 5 it goes from − to +, a minimum.
  - f′ 在 x = 1 处由正变负。在 x = 5 处由负变正，是极小值。

- [ ] **f′(x) = (x − 2)(x − 7). At which x does f have a local **maximum**?**
  - f′(x) = (x − 2)(x − 7)。f 在哪个 x 处取得**极大值**？
  - Answer: **2**
  - Why: f′ goes from + to − at x = 2. At x = 7 it goes from − to +, a minimum.
  - f′ 在 x = 2 处由正变负。在 x = 7 处由负变正，是极小值。

### Fundamental Theorem

- [ ] **g(x) = ∫ from 1 to x of √(t² + 9) dt. Find g′(4).**
  - g(x) = ∫ 从 1 到 x √(t² + 9) dt，求 g′(4)。
  - Answer: **5**
  - Why: g′(x) = √(x² + 9), so g′(4) = √25 = 5.
  - g′(x) = √(x² + 9)，所以 g′(4) = √25 = 5。

- [ ] **g(x) = ∫ from 2 to x of √(t² + 64) dt. Find g′(6).**
  - g(x) = ∫ 从 2 到 x √(t² + 64) dt，求 g′(6)。
  - Answer: **10**
  - Why: g′(x) = √(x² + 64), so g′(6) = √100 = 10.
  - g′(x) = √(x² + 64)，所以 g′(6) = √100 = 10。

### Area between curves

- [ ] **Find the area between y = 2x and y = x². Round to 2 decimals.**
  - 求 y = 2x 与 y = x² 之间的面积，保留两位小数。
  - Answer: **1.333 (accepts ±0.01)**
  - Why: They cross at 0 and 2: 4 − 8/3 = 4/3 ≈ 1.33.
  - 交点在 0 和 2：4 − 8/3 = 4/3 ≈ 1.33。

- [ ] **Find the area between y = x and y = x². Round to 2 decimals.**
  - 求 y = x 与 y = x² 之间的面积，保留两位小数。
  - Answer: **0.167 (accepts ±0.01)**
  - Why: They cross at 0 and 1: 1/2 − 1/3 = 1/6 ≈ 0.17.
  - 交点在 0 和 1：1/2 − 1/3 = 1/6 ≈ 0.17。

### Differential equations

- [ ] **dy/dt = 2y and y(0) = 5. Which is y(t)?**
  - dy/dt = 2y，y(0) = 5。y(t) 是哪一个？
  - Answer: **5e^(2t)**
  - Why: Growth proportional to size: y = y₀·e^(kt), with y₀ = 5 and k = 2.
  - 增长与数量成正比：y = y₀·e^(kt)，其中 y₀ = 5，k = 2。

- [ ] **dy/dt = 3y and y(0) = 4. Which is y(t)?**
  - dy/dt = 3y，y(0) = 4。y(t) 是哪一个？
  - Answer: **4e^(3t)**
  - Why: Growth proportional to size: y = y₀·e^(kt), with y₀ = 4 and k = 3.
  - 增长与数量成正比：y = y₀·e^(kt)，其中 y₀ = 4，k = 3。
