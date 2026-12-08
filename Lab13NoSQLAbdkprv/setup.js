use library_lab13;

// 1. Заполнение рабочей коллекции books (6 документов)
db.books.insertMany([
  { bookId: 101, title: "Мастер и Маргарита", author: "М. Булгаков", available: true },
  { bookId: 102, title: "1984", author: "Дж. Оруэлл", available: false },
  { bookId: 103, title: "Дюна", author: "Ф. Герберт", available: true },
  { bookId: 104, title: "Три товарища", author: "Э.М. Ремарк", available: true },
  { bookId: 105, title: "Преступление и наказание", author: "Ф. Достоевский", available: false },
  { bookId: 106, title: "Марсианин", author: "Э. Вейр", available: true }
]);

// 2. Заполнение защищённой коллекции loans (4 документа)
db.loans.insertMany([
  { loanId: 5001, bookId: 102, readerCard: "R-011", status: "active" },
  { loanId: 5002, bookId: 105, readerCard: "R-042", status: "active" },
  { loanId: 5003, bookId: 101, readerCard: "R-019", status: "returned" },
  { loanId: 5004, bookId: 103, readerCard: "R-088", status: "returned" }
]);

// 3. Заполнение журнала аудита audit_events
db.audit_events.insertMany([
  { eventId: 1, action: "init_db", actor: "system" },
  { eventId: 2, action: "seed_books", actor: "labadmin" }
]);

// 4. Создание пользовательских ролей (принцип минимальных привилегий)
db.createRole({
  role: "bookViewer",
  privileges: [{ resource: { db: "library_lab13", collection: "books" }, actions: ["find"] }],
  roles: []
});

db.createRole({
  role: "bookEditor",
  privileges: [{ resource: { db: "library_lab13", collection: "books" }, actions: ["find", "insert", "update", "remove"] }],
  roles: []
});

db.createRole({
  role: "libraryAuditor",
  privileges: [{ resource: { db: "library_lab13", collection: "audit_events" }, actions: ["find"] }],
  roles: []
});

// 5. Создание пользователей с интерактивным запросом пароля
db.createUser({ user: "viewer_lib", pwd: passwordPrompt(), roles: [{ role: "bookViewer", db: "library_lab13" }] });
db.createUser({ user: "editor_lib", pwd: passwordPrompt(), roles: [{ role: "bookEditor", db: "library_lab13" }] });
db.createUser({ user: "auditor_lib", pwd: passwordPrompt(), roles: [{ role: "libraryAuditor", db: "library_lab13" }] });
