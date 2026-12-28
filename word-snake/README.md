# Kindle 二年级英语单词贪吃蛇

这是适用于未越狱 Kindle 第八代（2016 年基础款）的离线 AZW3 电子书。孩子看中文意思，点方向键，让小蛇吃掉对应的英文单词。

## 传到 Kindle

只需复制 **`dist/Word_Snake_Grade2.azw3`**，无需转换或越狱。

1. 用支持数据传输的 Micro-USB 线连接 Kindle 和电脑。
2. 把 `Word_Snake_Grade2.azw3` 复制到 Kindle 的 **`documents`** 文件夹。
3. 安全弹出 Kindle，在书库中打开 **《单词贪吃蛇》**，竖屏使用。
4. 根据孩子的课本选择教材版本和关卡。

Kindle 会记住上次阅读位置。要回到首页，可点屏幕顶部，进入目录，选择“首页”。

## 玩法

- 屏幕上方显示一个中文意思。棋盘上的 A、B 是两个英文单词，下方的大按钮写着方向和对应单词。
- 点正确的方向键，小蛇会直线前进一到两格，吃掉单词并长一节。
- 第一次就吃对得 1 分。选错时会显示所选单词的意思，小蛇不动；再选正确方向，小蛇仍会吃掉单词并变长，但这个单词不得分。
- 每关 4 到 5 个单词。小蛇从 2 节开始，每关结束时显示得分和长度。

## 设备限制

通过 USB 复制到 `documents` 的 Kindle 电子书不能运行 JavaScript，因此无法实现自动、连续移动的贪吃蛇。本游戏使用预先生成的页面和书内链接，孩子每点一次，小蛇才移动一次。没有动画、声音，也不保存多局成绩。

Kindle 自带的网页浏览器支持 JavaScript，但需要通过网络打开网页，而且墨水屏刷新较慢，不适合流畅的实时游戏。本项目没有采用需要联网的方式。

请使用可重排的 AZW3：亚马逊说明，Kindle 电子阅读器上的固定版式电子书不支持书内链接。游戏时请点带下划线的按钮；左右滑动翻页可能跳到其他页面。如果一页内容分成两屏，请调小字号或页边距。

## 单词来源

同一个文件包含两个版本，请按孩子实际使用的课本选择：

- **新版教材（2025年起）**：上海教育出版社《小学英语 二年级上册》，共 10 个单元、43 个单词和短语。依据该教材第 65–66 页 Word bank 的[公开预览](https://www.yeyulingfeng.com/wendang/91865005.html)，并与[教习网](https://yyld.51jiaoxi.com/ershang/njshbdb_danci.html)和[麦喵教材资料](https://books.memocard.cn/books/1771/)交叉核对。教材目录和 Word bank 都包含 `get dressed`，因此本游戏也收录了这个短语。上海市教委的[2025 年秋季教学用书目录](https://edu.sh.gov.cn/mbjy_fgwx_qt/20250815/a8a2ddc32dce4701af24f663381cf45c.html)列出了这本二年级第一学期英语教材。
- **旧版牛津上海版**：《牛津英语（上海版）》二年级第一学期，共 4 个模块、41 个核心单词。依据[轻松背单词](http://www.qsbdc.com/learn_book/word_list.php?book_id=1422)的四个模块词表，并与[开开英语翻译](https://fanyi.kkabc.com/list/bk_29658c)及[抗遗忘单词表](https://word.threeher.cn/books/0eeabad6b5c975a4/)交叉核对。这里收录的是这些来源共同列出的核心单词，课文中的其他词语未全部收录。

词条保存在 `words.json` 中。中文释义为适合儿童阅读的简短译法。

## 验证

在仓库根目录运行以下命令。验证程序会解码实际生成的 AZW3，检查全部页面和链接。

```bash
python3 word-snake/verify.py
python3 word-snake/verify.py --browser
```

浏览器测试使用 600 × 720 像素的模拟阅读区域，模拟触摸操作。尚未在真实 Kindle 上测试。

## 重新生成

安装 [Calibre](https://calibre-ebook.com/) 后，在仓库根目录运行：

```bash
python3 -m pip install -r word-snake/requirements.txt
python3 word-snake/build.py
```

修改词条后，如果出现字体子集中没有的汉字，请安装 `fonts-wqy-microhei` 并重新构建。内嵌字体来自文泉驿微米黑，许可见 `assets/FONT-LICENSE.txt` 和 `assets/Apache-2.0.txt`。

## 参考资料

- [Amazon：Kindle 出版指南](http://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf)
- [Amazon：Kindle 书内链接指南](https://kdp.amazon.com/en_US/help/topic/GQ6JQ7FM6C72HE4X)
- [Amazon：Kindle 第八代用户指南](https://d1ergij2b6wmg5.cloudfront.net/kug/kindle_8th/v1/en-US/html/kug.html)
