# Easy ERP

依据《公司内部 ERP 网站系统设计方案》实现的内部 ERP（订单四阶段工作台 + 独立库存 + 通知）。

## Docker 一键启动

```bash
cp .env.example .env
# 前端镜像使用预构建 dist：先本地 npm run build
cd frontend && npm install && npm run build && cd ..
docker compose up -d --build
```

浏览器访问：http://localhost

## 本地开发（无需 Compose）

```bash
# 后端
cd backend
pip install -r requirements.txt
set USE_SQLITE=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 8000

# 前端（另开终端）
cd frontend
npm install
npm run dev
# 或 npm run build && npm run preview
```

访问：http://localhost:3000 （已代理 `/api` → `8000`）

## 演示账号

| 用户名 | 密码 | 角色 |
|--------|------|------|
| admin | admin123 | 管理员（可审核附件、人员开户） |
| purchase | purchase123 | 采购 |
| warehouse | warehouse123 | 仓库（可管库存） |
| production | production123 | 生产 |

## 功能入口

- 订单管理：列表 / 新建 / 订单内四阶段（文件+留言；采购/仓库/生产附件需管理员审核）
- 库存管理：仓库/管理员可增减；采购/生产只读
- 人员权限：管理员开设账号与改角色
- 通知：四阶段留言与上传动态
- 中/韩双语切换
