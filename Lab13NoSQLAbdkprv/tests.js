use library_lab13;

// === Тесты для viewer_lib ===
db.books.findOne({ bookId: 101 }); // Ожидается: успех (документ)
db.books.insertOne({ bookId: 999, title: "Тест", author: "Тест", available: true }); // Ожидается: Unauthorized
db.loans.findOne({ loanId: 5001 }); // Ожидается: Unauthorized

// === Тесты для editor_lib ===
db.books.findOne({ bookId: 102 }); // Ожидается: успех (документ)
db.books.insertOne({ bookId: 107, title: "Хоббит", author: "Дж. Толкин", available: true }); // Ожидается: успех
db.loans.findOne({ loanId: 5001 }); // Ожидается: Unauthorized

// === Тесты для auditor_lib ===
db.audit_events.findOne({ eventId: 1 }); // Ожидается: успех (документ)
db.books.findOne({ bookId: 101 }); // Ожидается: Unauthorized
