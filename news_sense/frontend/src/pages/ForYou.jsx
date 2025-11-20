import React, { useEffect, useState, useRef } from "react";
import axios from "axios";
import "../App.css";
import { useNavigate } from "react-router-dom";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

const formatCategory = (cat) => {
  if (!cat) return "Other";
  return cat.charAt(0).toUpperCase() + cat.slice(1);
};

const ForYou = () => {
  const [articles, setArticles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedArticle, setSelectedArticle] = useState(null);
  const [summary, setSummary] = useState("");
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const watchTimeRefs = useRef({});
  const navigate = useNavigate();

  useEffect(() => {
    const fetchPersonalizedNews = async () => {
      try {
        const res = await axios.get("http://127.0.0.1:8000/news/for-you");
        const data = res.data.articles || [];

        if (data.length === 0) {
          setError("No personalized articles available yet.");
        }

        setArticles(data);
      } catch (err) {
        console.error("Error fetching personalized news:", err);
        setError("Failed to fetch personalized news. Please try again later.");
      } finally {
        setLoading(false);
      }
    };

    fetchPersonalizedNews();
  }, []);

  const openArticle = (article) => {
    if (article.news_link) {
      window.open(article.news_link, "_blank", "noopener,noreferrer");
    } else if (article.reddit_link) {
      window.open(article.reddit_link, "_blank", "noopener,noreferrer");
    }
  };

  useEffect(() => {
    if (isDialogOpen && selectedArticle) {
      const headline = selectedArticle.headline;
      const startTime = Date.now();
      watchTimeRefs.current[headline] = startTime;

      return () => {
        const endTime = Date.now();
        const watchTime = Math.round((endTime - startTime) / 1000);
        if (watchTime > 0) {
          trackWatchTime(headline, watchTime, selectedArticle?.category);
        }
        delete watchTimeRefs.current[headline];
      };
    }
  }, [isDialogOpen, selectedArticle]);

  const trackWatchTime = async (headline, watchTime, category) => {
    try {
      await axios.post("http://127.0.0.1:8000/analytics/watch-time", {
        headline,
        category,
        watch_time: watchTime,
      });
    } catch (err) {
      console.error("Error tracking watch time:", err);
    }
  };

  const trackRedditClick = async (article) => {
    try {
      await axios.post("http://127.0.0.1:8000/analytics/reddit-click", {
        headline: article.headline,
        category: article.category,
      });
    } catch (err) {
      console.error("Error tracking reddit click:", err);
    }
  };

  const handleReadMore = async (article) => {
    setSelectedArticle(article);
    setIsDialogOpen(true);
    setSummary("");
    setSummaryLoading(true);

    try {
      await axios.post("http://127.0.0.1:8000/analytics/read-more-click", {
        headline: article.headline,
        category: article.category,
      });
    } catch (err) {
      console.error("Error tracking read more click:", err);
    }

    try {
      const res = await axios.post("http://127.0.0.1:8000/news/summary", {
        headline: article.headline,
        news_link: article.news_link,
      });
      setSummary(res.data.summary || "Summary not available.");
    } catch (err) {
      console.error("Error fetching summary:", err);
      setSummary("Failed to generate summary. Please try again later.");
    } finally {
      setSummaryLoading(false);
    }
  };

  const ArticleCard = ({ article }) => (
    <div className="news-card">
      <div className="news-meta">
        <span className="news-category">{formatCategory(article.category)}</span>
        {typeof article.blended_score === "number" && (
          <span className="news-score">
            Score {(article.blended_score * 100).toFixed(0)}%
          </span>
        )}
      </div>

      <h2>
        <a
          href={article.news_link || "#"}
          target="_blank"
          rel="noopener noreferrer"
          className="headline-link"
        >
          {article.headline}
        </a>
      </h2>

      <div
        className="discuss-reddit"
        style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}
      >
        <button
          onClick={() => handleReadMore(article)}
          className="discuss-button active"
          style={{ backgroundColor: "#4CAF50", color: "white" }}
        >
          Read more
        </button>
        <button
          onClick={() => openArticle(article)}
          className="discuss-button active"
          disabled={!article.news_link && !article.reddit_link}
        >
          Open article
        </button>
        {article.reddit_link ? (
          <button
            onClick={() => {
              trackRedditClick(article);
              window.open(article.reddit_link, "_blank", "noopener,noreferrer");
            }}
            className="discuss-button active"
          >
            Discuss on Reddit
          </button>
        ) : (
          <button className="discuss-button disabled" disabled>
            No Reddit Thread
          </button>
        )}
      </div>
    </div>
  );

  if (loading) {
    return (
      <div className="loading-screen">
        <div className="spinner"></div>
        <p>Loading personalized feed...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="error-message text-center mt-10">
        <h2>⚠️ {error}</h2>
        <button onClick={() => window.location.reload()} className="retry-btn">
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="news-container">
      <div className="section-header">
        <h2 className="section-title">For You</h2>
        <p className="section-description">
          Ranked by your latest blended category scores. Interact with stories
          on the dashboard, then refresh to see updated recommendations.
        </p>
      </div>

      <button className="discuss-button active" onClick={() => navigate("/dashboard")}>
        ← Back to dashboard
      </button>

      {articles.length === 0 ? (
        <p className="section-empty">
          No personalized stories yet. Explore the dashboard to build your feed.
        </p>
      ) : (
        <div className="news-grid">
          {articles.map((article, idx) => (
            <ArticleCard key={`${article.headline}-${idx}`} article={article} />
          ))}
        </div>
      )}

      <Dialog open={isDialogOpen} onOpenChange={setIsDialogOpen}>
        <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{selectedArticle?.headline}</DialogTitle>
            <DialogDescription>
              {selectedArticle?.news_link && (
                <a
                  href={selectedArticle.news_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-500 hover:underline"
                >
                  Read full article →
                </a>
              )}
            </DialogDescription>
          </DialogHeader>
          <div className="mt-4">
            {summaryLoading ? (
              <div className="text-center py-4">
                <div className="spinner"></div>
                <p>Generating summary...</p>
              </div>
            ) : (
              <div className="prose max-w-none">
                <p className="text-gray-700 leading-relaxed whitespace-pre-wrap">
                  {summary || "Loading summary..."}
                </p>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default ForYou;

