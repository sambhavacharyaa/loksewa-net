(function () {
  function csrftoken() {
    var match = document.cookie.match("(^|;)\\s*csrftoken\\s*=\\s*([^;]+)");
    return match ? decodeURIComponent(match[2]) : "";
  }

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrftoken() },
      credentials: "same-origin",
      body: JSON.stringify(body),
    }).then(function (res) {
      return res.json();
    });
  }

  // --- Mark as read ----------------------------------------------------

  var markReadWrap = document.querySelector(".notes-mark-read");
  var markReadBtn = document.querySelector(".js-mark-read");
  if (markReadBtn && markReadWrap) {
    markReadBtn.addEventListener("click", function () {
      var url = markReadWrap.getAttribute("data-mark-read-url");
      var doneLabel = markReadBtn.getAttribute("data-done-label") || markReadBtn.textContent.trim();
      postJson(url, {}).then(function () {
        var iconMarkup = markReadBtn.querySelector(".icon") ? markReadBtn.querySelector(".icon").outerHTML : "";
        markReadWrap.innerHTML = '<span class="notes-mark-read__done">' + iconMarkup + doneLabel + "</span>";
      });
    });
  }

  // --- Mistake report ----------------------------------------------------

  var reportForm = document.querySelector(".js-mistake-report-form");
  if (reportForm) {
    reportForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var formData = new FormData(reportForm);
      fetch(reportForm.action, {
        method: "POST",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
        body: formData,
      }).then(function () {
        reportForm.querySelectorAll("textarea, input[type=text], button[type=submit]").forEach(function (el) {
          el.disabled = true;
        });
        var thanks = reportForm.querySelector(".notes-report__thanks");
        if (thanks) thanks.classList.remove("is-hidden");
      });
    });
  }

  // --- Quiz ----------------------------------------------------------------

  var quiz = document.getElementById("notes-quiz");
  if (!quiz) return;

  var mcqs = JSON.parse(quiz.querySelector(".notes-quiz__mcq-data").content.textContent || "[]");
  var submitUrl = quiz.getAttribute("data-submit-url");
  var token = quiz.getAttribute("data-token");
  var questionOfTemplate = quiz.getAttribute("data-i18n-question-of") || "Question {current} of {total}";

  var introEl = quiz.querySelector(".notes-quiz__intro");
  var playEl = quiz.querySelector(".notes-quiz__play");
  var resultEl = quiz.querySelector(".notes-quiz__result");
  var progressTextEl = quiz.querySelector(".notes-quiz__progress-text");
  var questionEl = quiz.querySelector(".notes-quiz__question");
  var optionsEl = quiz.querySelector(".notes-quiz__options");
  var explanationEl = quiz.querySelector(".notes-quiz__explanation");
  var nextBtn = quiz.querySelector(".js-quiz-next");
  var startBtn = quiz.querySelector(".js-quiz-start");
  var retakeBtn = quiz.querySelector(".js-quiz-retake");
  var scoreEl = quiz.querySelector(".notes-quiz__score");
  var nextBtnDefaultLabel = nextBtn.textContent;

  var currentIndex = 0;
  var answers = {};
  var answered = false;
  var streakCount = 0;
  var passingScore = parseInt(quiz.getAttribute("data-passing-score"), 10) || 0;

  function renderQuestion() {
    var mcq = mcqs[currentIndex];
    answered = false;
    progressTextEl.textContent = questionOfTemplate
      .replace("{current}", String(currentIndex + 1))
      .replace("{total}", String(mcqs.length));
    questionEl.textContent = mcq.question_ne;
    explanationEl.classList.add("is-hidden");
    explanationEl.textContent = "";
    optionsEl.innerHTML = "";
    nextBtn.disabled = true;
    nextBtn.textContent = nextBtnDefaultLabel;

    mcq.options.forEach(function (opt) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "notes-quiz__option";
      btn.textContent = opt.text_ne;
      btn.dataset.key = opt.key;
      btn.addEventListener("click", function () {
        if (answered) return;
        answered = true;
        answers[mcq.id] = opt.key;
        var isCorrect = opt.key === mcq.correct_option_key;
        optionsEl.querySelectorAll(".notes-quiz__option").forEach(function (b) {
          b.disabled = true;
          if (b.dataset.key === mcq.correct_option_key) {
            b.classList.add("notes-quiz__option--correct");
          } else if (b === btn) {
            b.classList.add("notes-quiz__option--incorrect");
          }
        });
        if (window.QuizFX) {
          if (isCorrect) {
            streakCount += 1;
            window.QuizFX.correct();
            window.QuizFX.streak(streakCount);
          } else {
            streakCount = 0;
            window.QuizFX.wrong();
          }
        }
        if (mcq.explanation_ne) {
          explanationEl.textContent = mcq.explanation_ne;
          explanationEl.classList.remove("is-hidden");
        }
        nextBtn.disabled = false;
        nextBtn.textContent = currentIndex === mcqs.length - 1 ? quiz.getAttribute("data-submit-label") || nextBtn.textContent : nextBtn.textContent;
      });
      optionsEl.appendChild(btn);
    });
  }

  function finishQuiz() {
    postJson(submitUrl, { answers: answers, token: token }).then(function (data) {
      playEl.classList.add("is-hidden");
      resultEl.classList.remove("is-hidden");
      var scoreText = data.score + " / " + data.total;
      scoreEl.textContent = scoreText;
      if (window.QuizFX) {
        window.QuizFX.complete({ passed: data.score >= passingScore });
        if (data.awarded_points > 0) window.QuizFX.reward();
      }
      if (data.awarded_points > 0) {
        var toast = document.createElement("div");
        toast.className = "points-toast points-toast--visible";
        toast.textContent = "+" + data.awarded_points;
        document.body.appendChild(toast);
        setTimeout(function () {
          toast.classList.remove("points-toast--visible");
          setTimeout(function () {
            toast.remove();
          }, 300);
        }, 2600);
      }
    });
  }

  startBtn.addEventListener("click", function () {
    introEl.classList.add("is-hidden");
    playEl.classList.remove("is-hidden");
    currentIndex = 0;
    answers = {};
    streakCount = 0;
    renderQuestion();
  });

  nextBtn.addEventListener("click", function () {
    if (!answered) return;
    if (currentIndex < mcqs.length - 1) {
      currentIndex += 1;
      renderQuestion();
    } else {
      finishQuiz();
    }
  });

  retakeBtn.addEventListener("click", function () {
    resultEl.classList.add("is-hidden");
    introEl.classList.remove("is-hidden");
  });
})();
