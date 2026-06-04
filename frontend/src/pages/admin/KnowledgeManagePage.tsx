// 知识库管理页面

import { useState, useEffect, useCallback } from 'react';

interface KnowledgeItem {
  id: number;
  title: string;
  content: string;
  category: string;
  tags: string;
  source: string;
  source_url: string;
  updated_at: string;
}

const CATEGORIES = [
  '原料知识', '工艺知识', '质量标准', '行业术语',
  '市场行情', '采购指南', '仓储物流', '其他',
];

export function KnowledgeManagePage() {
  const [items, setItems] = useState<KnowledgeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [showImport, setShowImport] = useState(false);
  const [importText, setImportText] = useState('');
  const [importing, setImporting] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({ title: '', content: '', category: '', tags: '', source: '', source_url: '' });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState({ title: '', content: '', category: '', tags: '', source: '', source_url: '' });
  const [saving, setSaving] = useState(false);

  const editing = editingId !== null;

  const authHeaders = () => ({
    Authorization: `Bearer ${localStorage.getItem('admin_token')}`,
  });

  const loadItems = useCallback(async () => {
    setLoading(true);
    try {
      const url = categoryFilter ? `/api/admin/knowledge?category=${encodeURIComponent(categoryFilter)}` : '/api/admin/knowledge';
      const res = await fetch(url, { headers: authHeaders() });
      if (res.status === 401) {
        localStorage.removeItem('admin_token');
        localStorage.removeItem('admin_token_expiry');
        window.location.reload();
        return;
      }
      const data = await res.json();
      setItems(Array.isArray(data) ? data : []);
    } catch (e) {
      console.error('加载知识库失败:', e);
    } finally {
      setLoading(false);
    }
  }, [categoryFilter]);

  useEffect(() => { loadItems(); }, [loadItems]);

  const showMsg = (m: string) => { setMessage(m); setTimeout(() => setMessage(null), 4000); };

  const handleCreate = async () => {
    if (!createForm.title.trim()) return;
    setSaving(true);
    try {
      const res = await fetch('/api/admin/knowledge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          title: createForm.title,
          content: createForm.content,
          category: createForm.category || '其他',
          tags: createForm.tags,
          source: createForm.source,
          source_url: createForm.source_url,
        }),
      });
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '创建失败'); }
      showMsg('创建成功');
      setCreateForm({ title: '', content: '', category: '', tags: '', source: '', source_url: '' });
      setShowCreate(false);
      loadItems();
    } catch (e) { showMsg(e instanceof Error ? e.message : '创建失败'); }
    finally { setSaving(false); }
  };

  const handleUpdate = async (id: number) => {
    if (!editForm.title.trim()) return;
    setSaving(true);
    try {
      const res = await fetch(`/api/admin/knowledge/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          title: editForm.title,
          content: editForm.content,
          category: editForm.category || '其他',
          tags: editForm.tags,
          source: editForm.source,
          source_url: editForm.source_url,
        }),
      });
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '更新失败'); }
      showMsg('更新成功');
      setEditingId(null);
      setEditForm({ title: '', content: '', category: '', tags: '', source: '', source_url: '' });
      loadItems();
    } catch (e) { showMsg(e instanceof Error ? e.message : '更新失败'); }
    finally { setSaving(false); }
  };

  const handleDelete = async (id: number) => {
    if (!confirm('确定删除此条目？')) return;
    try {
      const res = await fetch(`/api/admin/knowledge/${id}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      if (!res.ok) throw new Error('删除失败');
      showMsg('已删除');
      if (editingId === id) { setEditingId(null); setEditForm({ title: '', content: '', category: '', tags: '', source: '', source_url: '' }); }
      loadItems();
    } catch (e) { showMsg(e instanceof Error ? e.message : '删除失败'); }
  };

  const startEdit = (item: KnowledgeItem) => {
    setEditingId(item.id);
    setEditForm({
      title: item.title,
      content: item.content || '',
      category: item.category || '',
      tags: item.tags || '',
      source: item.source || '',
      source_url: item.source_url || '',
    });
  };

  const handleBatchImport = async () => {
    if (!importText.trim()) return;
    setImporting(true);
    try {
      const lines = importText.split('\n').filter((l) => l.trim());
      const importItems = lines.map((line) => {
        const parts = line.split('|').map((s) => s.trim());
        return {
          title: parts[0] || '未命名',
          content: parts[1] || '',
          category: parts[2] || '其他',
          tags: '',
          source: '',
          source_url: '',
        };
      });
      const res = await fetch('/api/admin/knowledge/batch-import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({ items: importItems }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || '导入失败');
      showMsg(`导入完成：${data.imported}/${data.total} 条${data.errors.length ? `，${data.errors.length} 条失败` : ''}`);
      setImportText('');
      setShowImport(false);
      loadItems();
    } catch (e) { showMsg(e instanceof Error ? e.message : '导入失败'); }
    finally { setImporting(false); }
  };

  const inputCls = 'w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm';

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold text-text">知识库管理</h1>
          <p className="text-sm text-text-muted mt-1">管理羽绒行业专业知识条目（共 {items.length} 条）</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setShowImport(!showImport)}
            className="px-4 py-2 border border-border rounded-md text-sm font-medium text-text-secondary hover:bg-surface transition-fast"
          >
            {showImport ? '取消导入' : '批量导入'}
          </button>
          <button
            onClick={() => { setShowCreate(!showCreate); if (showCreate) setCreateForm({ title: '', content: '', category: '', tags: '', source: '', source_url: '' }); }}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
          >
            {showCreate ? '取消' : '新建条目'}
          </button>
        </div>
      </div>

      {message && (
        <div className="bg-up/10 border border-up/20 rounded-lg p-4 text-sm text-up">{message}</div>
      )}

      {showImport && (
        <div className="bg-surface rounded-lg border border-border p-5 space-y-3">
          <h2 className="font-heading font-semibold text-text">批量导入</h2>
          <p className="text-xs text-text-muted">每行一条，格式：<code className="bg-bg px-1 rounded">标题 | 内容 | 分类</code>，分类可省略，默认为"其他"</p>
          <textarea
            className={inputCls}
            rows={8}
            placeholder={`羽绒 | 填充在服装中的材料，分为鸭绒和鹅绒 | 原料知识\n蓬松度 | 衡量羽绒保暖性的核心指标 | 质量标准\n充绒量 | 服装中填充羽绒的总重量 | 质量标准`}
            value={importText}
            onChange={(e) => setImportText(e.target.value)}
          />
          <button
            onClick={handleBatchImport}
            disabled={importing || !importText.trim()}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
          >
            {importing ? '导入中...' : '开始导入'}
          </button>
        </div>
      )}

      {showCreate && (
        <div className="bg-surface rounded-lg border border-primary/20 p-4 space-y-3">
          <h2 className="font-heading font-semibold text-primary text-sm">新建条目</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input className={inputCls} placeholder="标题 *" value={createForm.title} onChange={(e) => setCreateForm({ ...createForm, title: e.target.value })} />
            <select className={inputCls} value={createForm.category} onChange={(e) => setCreateForm({ ...createForm, category: e.target.value })}>
              <option value="">选择分类</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input className={inputCls} placeholder="来源（可选）" value={createForm.source} onChange={(e) => setCreateForm({ ...createForm, source: e.target.value })} />
          </div>
          <textarea className={inputCls} rows={3} placeholder="内容..." value={createForm.content} onChange={(e) => setCreateForm({ ...createForm, content: e.target.value })} />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input className={inputCls} placeholder="标签（逗号分隔）" value={createForm.tags} onChange={(e) => setCreateForm({ ...createForm, tags: e.target.value })} />
            <input className={inputCls} placeholder="来源URL（可选）" value={createForm.source_url} onChange={(e) => setCreateForm({ ...createForm, source_url: e.target.value })} />
          </div>
          <button onClick={handleCreate} disabled={saving || !createForm.title.trim()} className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
            {saving ? '保存中...' : '创建'}
          </button>
        </div>
      )}

      {editing && (
        <div className="bg-up/5 rounded-lg border border-up/20 p-4 space-y-3">
          <h2 className="font-heading font-semibold text-up text-sm">编辑条目 #{editingId}</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input className={inputCls} placeholder="标题 *" value={editForm.title} onChange={(e) => setEditForm({ ...editForm, title: e.target.value })} />
            <select className={inputCls} value={editForm.category} onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}>
              <option value="">选择分类</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input className={inputCls} placeholder="来源（可选）" value={editForm.source} onChange={(e) => setEditForm({ ...editForm, source: e.target.value })} />
          </div>
          <textarea className={inputCls} rows={3} placeholder="内容..." value={editForm.content} onChange={(e) => setEditForm({ ...editForm, content: e.target.value })} />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input className={inputCls} placeholder="标签（逗号分隔）" value={editForm.tags} onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })} />
            <input className={inputCls} placeholder="来源URL（可选）" value={editForm.source_url} onChange={(e) => setEditForm({ ...editForm, source_url: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button onClick={() => handleUpdate(editingId)} disabled={saving || !editForm.title.trim()} className="px-4 py-2 bg-up text-white rounded-md text-sm font-medium hover:bg-up-dark transition-fast disabled:opacity-50">
              {saving ? '保存中...' : '保存修改'}
            </button>
            <button onClick={() => { setEditingId(null); setEditForm({ title: '', content: '', category: '', tags: '', source: '', source_url: '' }); }} className="px-4 py-2 border border-border rounded-md text-sm font-medium text-text-secondary hover:bg-surface transition-fast">
              取消
            </button>
          </div>
        </div>
      )}

      {/* 分类筛选 */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-sm text-text-muted mr-1">分类：</span>
        <button onClick={() => setCategoryFilter('')} className={`px-3 py-1 rounded-full text-xs font-medium transition-fast ${!categoryFilter ? 'bg-primary text-white' : 'bg-border text-text-secondary hover:text-text'}`}>全部</button>
        {CATEGORIES.map((c) => (
          <button key={c} onClick={() => setCategoryFilter(categoryFilter === c ? '' : c)} className={`px-3 py-1 rounded-full text-xs font-medium transition-fast ${categoryFilter === c ? 'bg-primary text-white' : 'bg-border text-text-secondary hover:text-text'}`}>
            {c}
          </button>
        ))}
      </div>

      {/* 知识列表 */}
      <div className="bg-surface rounded-lg border border-border overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-text-muted">加载中...</div>
        ) : items.length === 0 ? (
          <div className="p-8 text-center text-sm text-text-muted">暂无知识条目</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-bg/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted uppercase tracking-wider">ID</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted uppercase tracking-wider">标题</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted uppercase tracking-wider">分类</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted uppercase tracking-wider">来源</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted uppercase tracking-wider">更新时间</th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-text-muted uppercase tracking-wider">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-bg/30 transition-fast">
                    <td className="px-4 py-3 text-text-muted">{item.id}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-text">{item.title}</div>
                      {item.content && (
                        <div className="text-xs text-text-muted mt-1 line-clamp-2 max-w-md">{item.content.slice(0, 100)}{item.content.length > 100 ? '...' : ''}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded-full text-xs bg-primary/10 text-primary">{item.category || '其他'}</span>
                    </td>
                    <td className="px-4 py-3 text-text-muted">{item.source || '-'}</td>
                    <td className="px-4 py-3 text-text-muted">{item.updated_at}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <button onClick={() => startEdit(item)} className="px-2 py-1 text-xs text-primary hover:text-primary-dark transition-fast">编辑</button>
                      <button onClick={() => handleDelete(item.id)} className="px-2 py-1 text-xs text-down hover:text-red-700 transition-fast ml-2">删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
