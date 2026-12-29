# Kindle 二年级英语单词拼写

这是一本可离线使用的 AZW3 互动电子书，适用于未越狱的 Kindle 第八代。内容包括上海牛津英语二年级上册 10 个单元、43 个单词和短语。

## 传到 Kindle

1. 下载 **`dist/English_Spelling_Grade2.azw3`**。
2. 用 Micro-USB 数据线连接 Kindle 和电脑，把这个文件复制到 Kindle 的 **`documents`** 文件夹。
3. 安全弹出 Kindle，在书库中打开 **《英语单词拼写》**，竖屏使用。

## 玩法

- 在首页选择单元。页面上方显示图片和中文意思，中间用一行下划线空格显示已拼出的字母，下方是这个单词或短语中的字母按钮。
- 按顺序点字母。整个单词或短语拼对后加 1 分。选错时不加分，可以重新选择。
- 点“删除”删除最后一个字母或错误标记；点“重拼”从头拼写本题。改正后拼对，仍然得 1 分。
- 点“看答案”会显示正确答案，本题不得分。
- 每个单元单独计分，结束后可以重玩本单元、进入下一单元或返回目录。
- 同一个字母出现多次时，下方只显示一个，可以重复点击。单词之间的空格会自动填入，`ping-pong` 中的连字符需要自己点选。

## 教材版本和词汇

采用上海教育出版社 2025 年秋季启用的新教材《小学英语》二年级上册（沪教版五四制，通常也称牛津上海版）。词汇以公开转载的课本目录和第 65–66 页 Word bank 为准：

- [夜雨聆风：2025 上海沪教新版二年级上册英语](https://www.yeyulingfeng.com/wendang/91865005.html)
- [上海市教育委员会：2025 年秋季上海市编写教学用书目录](https://edu.sh.gov.cn/cmsres/3e/3e72a3d43d05429e9325d4b57cf499c3/f1b8612f871c899afe807885f18ad0aa.pdf)
- 交叉核对：[麦喵教材资料](https://books.memocard.cn/books/1771/)、[教习网](https://yyld.51jiaoxi.com/ershang/njshbdb_danci.html)。这两个词表都漏了第一单元的 `get dressed`，本游戏按课本目录和 Word bank 收录了这个短语。

无法确认孩子手中课本的具体印次。如果孩子使用的是分为 Module 1–4 的旧版课本，单元和词汇会不同。课本开头的 Starter 用于介绍人物、颜色和数字，没有列入书后的单元 Word bank，因此本游戏从 Unit 1 开始。

| 单元 | 名称 | 数量 | 单词和短语 |
| --- | --- | ---: | --- |
| 1 | My morning（我的早晨） | 5 | get up（起床）、brush my teeth（刷牙）、wash my face（洗脸）、get dressed（穿上衣服）、have breakfast（吃早餐） |
| 2 | My room（我的房间） | 3 | on the desk（在书桌上）、in the box（在盒子里）、under the bed（在床底下） |
| 3 | On the way（在路上） | 3 | by car（乘小汽车）、on foot（步行）、by bus（乘公共汽车） |
| 4 | Playing sports（体育运动） | 5 | run（跑）、jump（跳）、play ping-pong（打乒乓球）、play basketball（打篮球）、play football（踢足球） |
| 5 | In the sky（在天空中） | 5 | in the sky（在天空中）、star（星星）、sun（太阳）、cloud（云）、moon（月亮） |
| 6 | In the sea（在海里） | 4 | in the sea（在海里）、seahorse（海马）、dolphin（海豚）、clownfish（小丑鱼） |
| 7 | Seasons（四季） | 4 | spring（春天）、summer（夏天）、autumn（秋天）、winter（冬天） |
| 8 | Yummy fruit（美味水果） | 6 | fruit（水果）、apple（苹果）、pear（梨）、banana（香蕉）、grape（葡萄）、orange（橙子） |
| 9 | The five senses（五种感官） | 5 | smell（闻）、taste（尝）、touch（触摸）、see（看见）、hear（听见） |
| 10 | This is me（这就是我） | 3 | draw a picture（画画）、read a book（读书）、make breakfast（做早餐） |

## 设备限制

Kindle 电子书不能运行 JavaScript。游戏通过预先生成的页面和书内链接实现，没有动画、声音，也不会保存多局成绩。请点屏幕上的按钮；左右滑动翻页可能进入其他页面。中途想换单元，可以点屏幕顶部打开 Kindle 目录。

如果中文显示异常，请在显示设置中选择出版方字体或设备自带的中文字体。字号过大时，一题可能分成两屏，调小字号即可。Kindle 第八代没有前光，光线不足时请开灯。

## 重新生成和验证

安装 [Calibre](https://calibre-ebook.com/) 后，在仓库根目录运行：

```bash
python3 -m pip install -r spelling/requirements.txt
python3 spelling/build.py
python3 spelling/verify.py --browser
```

词汇保存在 `vocabulary.json`。图片已经生成并保存在 `assets/images/`，来源是 Noto Color Emoji 和自行绘制的图形；`make_pictures.py` 可在安装 Noto Color Emoji 后重新生成图片。中文字体来自文泉驿微米黑。相关许可见 `assets/`。

`verify.py` 已解码实际生成的 AZW3，检查了全部 4,931 个页面和 43,229 个链接，包括正确拼写、错误字母、删除、重拼和计分。浏览器测试使用解码后的页面，通过触摸完成了全部 10 个单元，并检查了 399 个代表页面在 600 × 800 像素屏幕上的布局，确认拼写区始终只有一行。尚未在真实 Kindle 上测试。
