# ShelfLint

**商品目录 CSV 上架前检查工具——在发布之前发现问题，而不是被平台下架之后。**

ShelfLint 检查 Shopify、WooCommerce 或供应商给的商品表格，找出那些悄悄
吃掉销量的毛病：SKU 重复、主图缺失、价格为 0、占位文本没删、英文
Listing 里还留着中文，以及「BPA-free / 食品级 / 抗菌 / 防水」这类可能被
平台要求提供证明的宣传话术。

它在本地运行、**零依赖**、不修改你的文件，也不会编造产品参数。风险话术
只会被标出来，由人来补检测报告或改措辞，而不是让 AI 悄悄改写。

## 快速开始

```bash
git clone https://github.com/danrenpangl/shelflint.git
cd shelflint
PYTHONPATH=src python3 -m shelflint examples/products.csv
```

也可以安装成命令：

```bash
pip install .
shelflint products.csv
```

## 检查内容

- **身份**：SKU 缺失/重复，标题缺失/重复/过长/全大写
- **价格**：缺失、非数字、为 0 或负数；划线价不是真折扣
- **图片**：主图缺失、图片不是完整 URL、alt 文本缺失
- **文案**：描述缺失或太短、供应商文案整段复制、占位文本（TBD、待填写等）
- **话术**：BPA-free、FDA approved、食品级/医用级、无毒、抗菌、治疗、
  防水（未标 IP 等级）、销量第一等中英文风险宣称
- **语言**：面向英文站点的 Listing 里残留中文
- **物流字段**：重量缺失/异常、库存异常、类目缺失、条码缺失

表头支持中英文（货号 / 商品名称 / 售价 / 主图 / 重量），供应商原表不用改
列名就能查；文件编码支持 UTF-8 和 GB18030。

## 常用参数

```bash
shelflint products.csv --format markdown --output report.md
shelflint products.csv --target-lang zh    # 中文站点：不报中文残留
shelflint products.csv --fail-on warning   # 更严格的 CI 门禁
```

发现 error 时退出码非零，可以直接放进 CI 或导入前脚本。

## 为什么做这个

卖家每天把供应商表格和 AI 生成的文案复制进店铺，里面常有没人核实过的
宣称（材质、认证、防水等级）和没人填的字段。平台恰恰会因为这些下架
Listing，买家也会因为实物与描述不符退货。ShelfLint 就是那道无聊但
确定的检查：不用 AI、不用 API key、不用把商品目录上传给任何人。

## 开源协议

MIT，见 [LICENSE](LICENSE)。
