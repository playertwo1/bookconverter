# Roadmap do Projeto

Planejamento de recursos e melhorias futuras para o **Bookconverter / Bilingual Book Maker**.

---

## 📌 Próximos Recursos Planejados

### 1. Envio Automático para Google Drive (Pasta `Livros`)
- **Objetivo:** Após a conclusão da tradução e a limpeza dos arquivos temporários, enviar automaticamente o livro traduzido final para a pasta `Livros` no Google Drive do usuário.
- **Abordagem Implementada:**
  - Integração direta via utilitário `gdrive` CLI para upload seguro na nuvem por ID de pasta (`1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2`).
  - Checkbox nativo na GUI (`traduzir_gui.bat`) e botão manual na aba de livros concluídos.
  - Confirmação de envio ao término da tradução no terminal (`traduzir.bat` e `traduzir_com_codex.bat`).
- **Status:** ✅ Concluído (Novembro de 2026).

---

### 2. Bot de Telegram como Front-end Alternativo
- **Objetivo:** Permitir enviar arquivos diretamente pelo Telegram no celular para serem processados na máquina local.
- **Documento detalhado:** Consulte [`bot/ROADMAP.md`](./bot/ROADMAP.md).
- **Status:** Planejado.

---

### 3. Melhorias Adicionais na Fila e Notificações
- Notificações nativas do sistema operacional (Windows Toast) ao concluir a tradução de todos os livros da fila.
- Opção de desligar ou suspender o computador ao finalizar a fila completa de conversões longas.
