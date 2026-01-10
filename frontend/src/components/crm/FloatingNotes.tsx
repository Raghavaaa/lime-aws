/**
 * Floating Notes - Mac-style notes panel in bottom-left
 * Auto-saves on every keystroke
 */

"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { Plus, Trash2, ChevronDown, StickyNote, Pencil, Check, X } from "lucide-react";

interface Note {
  id: string;
  title: string;
  content: string;
  timestamp: number;
}

export default function FloatingNotes() {
  const [isExpanded, setIsExpanded] = useState(false);
  const [notes, setNotes] = useState<Note[]>([]);
  const [selectedNote, setSelectedNote] = useState<Note | null>(null);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const saveTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);

  // Load notes from localStorage
  useEffect(() => {
    const savedNotes = localStorage.getItem("legalindia_notes");
    if (savedNotes) {
      const parsed = JSON.parse(savedNotes);
      setNotes(parsed);
    }
  }, []);

  // Focus rename input when renaming
  useEffect(() => {
    if (renamingId && renameInputRef.current) {
      renameInputRef.current.focus();
      renameInputRef.current.select();
    }
  }, [renamingId]);

  // Auto-save function with debounce
  const autoSave = useCallback((noteId: string, newTitle: string, newContent: string) => {
    if (saveTimeoutRef.current) {
      clearTimeout(saveTimeoutRef.current);
    }

    saveTimeoutRef.current = setTimeout(() => {
      const updatedNotes = notes.map((note) =>
        note.id === noteId
          ? { ...note, title: newTitle || "Untitled", content: newContent, timestamp: Date.now() }
          : note
      );
      localStorage.setItem("legalindia_notes", JSON.stringify(updatedNotes));
      setNotes(updatedNotes);
    }, 300);
  }, [notes]);

  // Cleanup timeout on unmount
  useEffect(() => {
    return () => {
      if (saveTimeoutRef.current) {
        clearTimeout(saveTimeoutRef.current);
      }
    };
  }, []);

  const handleTitleChange = (newTitle: string) => {
    setTitle(newTitle);
    if (selectedNote) {
      autoSave(selectedNote.id, newTitle, content);
    }
  };

  const handleContentChange = (newContent: string) => {
    setContent(newContent);
    if (selectedNote) {
      autoSave(selectedNote.id, title, newContent);
    }
  };

  const createNewNote = () => {
    const newNote: Note = {
      id: Date.now().toString(),
      title: "",
      content: "",
      timestamp: Date.now(),
    };
    const updatedNotes = [newNote, ...notes];
    localStorage.setItem("legalindia_notes", JSON.stringify(updatedNotes));
    setNotes(updatedNotes);
    setSelectedNote(newNote);
    setTitle("");
    setContent("");
  };

  const deleteNote = (noteId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const updatedNotes = notes.filter((note) => note.id !== noteId);
    localStorage.setItem("legalindia_notes", JSON.stringify(updatedNotes));
    setNotes(updatedNotes);
    if (selectedNote?.id === noteId) {
      setSelectedNote(null);
      setTitle("");
      setContent("");
    }
  };

  const startRename = (noteId: string, currentTitle: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setRenamingId(noteId);
    setRenameValue(currentTitle);
  };

  const confirmRename = (noteId: string) => {
    const updatedNotes = notes.map((note) =>
      note.id === noteId
        ? { ...note, title: renameValue || "Untitled", timestamp: Date.now() }
        : note
    );
    localStorage.setItem("legalindia_notes", JSON.stringify(updatedNotes));
    setNotes(updatedNotes);
    if (selectedNote?.id === noteId) {
      setTitle(renameValue || "Untitled");
      setSelectedNote({ ...selectedNote, title: renameValue || "Untitled" });
    }
    setRenamingId(null);
    setRenameValue("");
  };

  const cancelRename = () => {
    setRenamingId(null);
    setRenameValue("");
  };

  const selectNote = (note: Note) => {
    if (renamingId) return;
    setSelectedNote(note);
    setTitle(note.title);
    setContent(note.content);
  };

  const formatTime = (timestamp: number): string => {
    const date = new Date(timestamp);
    const now = new Date();
    const isToday = date.toDateString() === now.toDateString();

    if (isToday) {
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }
    return date.toLocaleDateString([], { month: 'short', day: 'numeric' });
  };

  // Collapsed state - more prominent button
  if (!isExpanded) {
    return (
      <button
        onClick={() => setIsExpanded(true)}
        className="fixed bottom-6 right-6 z-50 flex items-center gap-3 px-5 py-3 bg-gradient-to-r from-neutral-800 to-neutral-700 dark:from-neutral-700 dark:to-neutral-600 hover:from-neutral-900 hover:to-neutral-800 dark:hover:from-neutral-600 dark:hover:to-neutral-500 border border-neutral-600 dark:border-neutral-500 rounded-2xl shadow-2xl transition-all duration-300 hover:scale-105 hover:shadow-[0_20px_40px_rgba(0,0,0,0.3)]"
      >
        <StickyNote className="w-5 h-5 text-white" />
        <span className="text-base font-semibold text-white">Notes</span>
        {notes.length > 0 && (
          <span className="min-w-[24px] h-6 flex items-center justify-center px-2 bg-white/20 backdrop-blur-sm rounded-full text-xs font-bold text-white">{notes.length}</span>
        )}
      </button>
    );
  }

  // Expanded state - full notes panel
  return (
    <div className="fixed bottom-6 right-6 z-50 w-96 h-[28rem] bg-white/95 dark:bg-neutral-900/95 backdrop-blur-xl border border-neutral-200/50 dark:border-neutral-700/50 rounded-2xl shadow-2xl flex flex-col overflow-hidden transition-all duration-300">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 bg-neutral-50/80 dark:bg-neutral-800/80 backdrop-blur-sm border-b border-neutral-200/30 dark:border-neutral-700/30 transition-colors duration-300">
        <div className="flex items-center gap-2">
          <StickyNote className="w-4 h-4 text-neutral-600 dark:text-neutral-400" />
          <span className="text-sm font-medium text-neutral-800 dark:text-neutral-200">Notes</span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={createNewNote}
            className="p-1.5 hover:bg-neutral-200 dark:hover:bg-neutral-700 rounded transition-colors"
            title="New Note"
          >
            <Plus className="w-4 h-4 text-neutral-600 dark:text-neutral-400" />
          </button>
          <button
            onClick={() => setIsExpanded(false)}
            className="p-1.5 hover:bg-neutral-200 dark:hover:bg-neutral-700 rounded transition-colors"
            title="Minimize"
          >
            <ChevronDown className="w-4 h-4 text-neutral-600 dark:text-neutral-400" />
          </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        {/* Notes List */}
        <div className="w-28 border-r border-neutral-200 dark:border-neutral-700 overflow-y-auto bg-neutral-50 dark:bg-neutral-900">
          {notes.length === 0 ? (
            <div className="p-2 text-center">
              <p className="text-[10px] text-neutral-500 dark:text-neutral-500">No notes</p>
            </div>
          ) : (
            notes.map((note) => (
              <button
                key={note.id}
                onClick={() => selectNote(note)}
                className={`w-full text-left px-2 py-2 border-b border-neutral-100 dark:border-neutral-800 transition-colors group ${
                  selectedNote?.id === note.id
                    ? "bg-neutral-200 dark:bg-neutral-800"
                    : "hover:bg-neutral-100 dark:hover:bg-neutral-800/50"
                }`}
              >
                {renamingId === note.id ? (
                  <div className="flex items-center gap-1">
                    <input
                      ref={renameInputRef}
                      type="text"
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') confirmRename(note.id);
                        if (e.key === 'Escape') cancelRename();
                      }}
                      className="flex-1 text-xs bg-white dark:bg-neutral-700 border border-neutral-300 dark:border-neutral-600 rounded px-1 py-0.5 text-neutral-800 dark:text-neutral-200 focus:outline-none focus:border-neutral-500"
                      onClick={(e) => e.stopPropagation()}
                    />
                    <button
                      onClick={(e) => { e.stopPropagation(); confirmRename(note.id); }}
                      className="p-0.5 hover:bg-green-100 dark:hover:bg-green-900/30 rounded"
                    >
                      <Check className="w-3 h-3 text-green-600 dark:text-green-400" />
                    </button>
                    <button
                      onClick={(e) => { e.stopPropagation(); cancelRename(); }}
                      className="p-0.5 hover:bg-red-100 dark:hover:bg-red-900/30 rounded"
                    >
                      <X className="w-3 h-3 text-red-500 dark:text-red-400" />
                    </button>
                  </div>
                ) : (
                  <>
                    <p className="text-xs font-medium text-neutral-800 dark:text-neutral-200 truncate">
                      {note.title || "Untitled"}
                    </p>
                    <div className="flex items-center justify-between mt-0.5">
                      <p className="text-[9px] text-neutral-500 dark:text-neutral-500">
                        {formatTime(note.timestamp)}
                      </p>
                      <div className="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 transition-all">
                        <button
                          onClick={(e) => startRename(note.id, note.title, e)}
                          className="p-0.5 hover:bg-neutral-200 dark:hover:bg-neutral-700 rounded"
                          title="Rename"
                        >
                          <Pencil className="w-3 h-3 text-neutral-500 dark:text-neutral-400" />
                        </button>
                        <button
                          onClick={(e) => deleteNote(note.id, e)}
                          className="p-0.5 hover:bg-red-100 dark:hover:bg-red-900/30 rounded"
                          title="Delete"
                        >
                          <Trash2 className="w-3 h-3 text-red-500 dark:text-red-400" />
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </button>
            ))
          )}
        </div>

        {/* Note Editor */}
        <div className="flex-1 flex flex-col bg-white dark:bg-black">
          {selectedNote ? (
            <>
              <input
                value={title}
                onChange={(e) => handleTitleChange(e.target.value)}
                placeholder="Title"
                className="px-3 py-2 text-sm font-medium border-b border-neutral-100 dark:border-neutral-800 bg-transparent text-neutral-800 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-500 focus:outline-none"
              />
              <textarea
                value={content}
                onChange={(e) => handleContentChange(e.target.value)}
                placeholder="Start typing..."
                className="flex-1 px-3 py-2 text-xs bg-transparent text-neutral-700 dark:text-neutral-300 placeholder:text-neutral-400 dark:placeholder:text-neutral-500 focus:outline-none resize-none leading-relaxed"
              />
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center">
              <button
                onClick={createNewNote}
                className="flex flex-col items-center gap-1 text-neutral-400 dark:text-neutral-500 hover:text-neutral-600 dark:hover:text-neutral-300"
              >
                <Plus className="w-5 h-5" />
                <span className="text-xs">New Note</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
