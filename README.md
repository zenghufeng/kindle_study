# Kindle 二年级英语单词闯关

这是一本可离线使用的 AZW3 互动电子书，适用于未越狱的 Kindle 第八代（2016 年基础款）。共 10 道题：5 道看英文选中文意思，5 道看黑白图片选英文单词。

## 传到 Kindle

只需复制 **`dist/English_Quiz_Grade2.azw3`**，无需在家长电脑上转换。

1. 把 `English_Quiz_Grade2.azw3` 下载到电脑。
2. 用支持数据传输的 Micro-USB 线连接 Kindle 和电脑。
3. 打开名为 Kindle 的磁盘，把文件复制到 **`documents`** 文件夹。
4. 在电脑上安全弹出 Kindle，再拔掉数据线。
5. 在 Kindle 的“我的书库”中打开 **《英语单词闯关》**，竖屏使用，点“开始闯关”。

如果找不到书，把书库筛选设为“已下载”。Kindle 会记住上次阅读位置；要重玩，可点屏幕顶部，进入“前往”或目录，选择“开始闯关”。

## 玩法

孩子点带下划线的答案，页面会显示答对或答错。第一次就答对得 1 分。答错后可以再选一次；第二次仍答错会显示正确答案。最后显示总分，可以返回首页重新开始。

## 设备限制

- Kindle 第八代原生支持 AZW3、AZW、无版权保护的 MOBI、PDF 和 TXT。HTML 需要转换后才能作为书阅读。
- 可重排的 AZW3 支持书内链接，因此孩子可以通过点选答案查看反馈。Kindle 电子书不支持 JavaScript，这不是平板式应用：没有动画、声音或跨局保存的成绩。得分由预先生成的分支页面记录。
- 请点链接文字，不要左右滑动翻页。电子书无法阻止手动翻页，手动翻页可能提前看到答案或进入其他分数的页面。
- 亚马逊说明，固定版式 Kindle 电子书在电子阅读器上不支持书内链接。PDF 链接在不同 Kindle 上表现不一致，所以没有采用 PDF。
- 实验性浏览器支持 JavaScript，但需要 Wi-Fi；通过浏览器打开本地 HTML 的方法只见于非官方讨论，且因固件而异。
- 文件内嵌了中文字体子集。如果中文显示异常，可在显示设置中选择“出版方字体”或设备自带的中文字体。字号过大时，一题可能分成两屏，调小字号即可。
- 本机没有前光，光线不足时请开灯。

## 验证情况

`verify.py` 会解码实际生成的 AZW3，检查全部 342 个页面和 562 个链接，包括每个选项、重试、0 到 10 分以及重新开始。浏览器测试使用解码后的页面，完成全对、部分答对和全错三轮，并检查 600 × 720 像素阅读区域内的布局。

尚未在真实 Kindle 上测试。首次使用时，请在设备上确认中文、图片、每个选项的触摸区域和跳转是否正常。

## 重新生成

安装 [Calibre](https://calibre-ebook.com/) 后运行：

```bash
python3 -m pip install -r requirements.txt
python3 build.py
python3 verify.py
python3 verify.py --browser
```

题目保存在 `questions.json`。如果修改题目后出现现有字体子集中没有的汉字，需要安装 `fonts-wqy-microhei`，构建脚本会重新生成字体子集。浏览器测试会优先使用本机的 Chrome 或 Chromium。

内嵌字体来自文泉驿微米黑，许可见 `assets/FONT-LICENSE.txt` 和 `assets/Apache-2.0.txt`。

## 参考资料

- [Amazon：Kindle 第八代用户指南](https://d1ergij2b6wmg5.cloudfront.net/kug/kindle_8th/v1/en-US/html/kug.html)
- [MobileRead：Kindle 8 支持的格式](https://wiki.mobileread.com/wiki/Kindle_8)
- [Amazon：Kindle 书内链接指南](https://kdp.amazon.com/en_US/help/topic/GQ6JQ7FM6C72HE4X)
- [Amazon：Kindle 出版指南](http://kindlegen.s3.amazonaws.com/AmazonKindlePublishingGuidelines.pdf)
- [MobileRead：实验性浏览器打开本地文件](https://www.mobileread.com/forums/showthread.php?t=286434)
- [Amazon 论坛：不同 Kindle 上的 PDF 链接](https://uk.amazonforum.com/s/question/0D56Q0000BL2E6lSQF/pdf-document-hyperlinks-dont-work-on-scribe-but-do-work-on-paperwhite)
